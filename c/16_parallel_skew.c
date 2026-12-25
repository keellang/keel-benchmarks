#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
typedef HANDLE th_t;
typedef SRWLOCK lock_t;
typedef CONDITION_VARIABLE cv_t;
#define LINIT(x) InitializeSRWLock(x)
#define LOCK(x) AcquireSRWLockExclusive(x)
#define UNLOCK(x) ReleaseSRWLockExclusive(x)
#define CVINIT(c) InitializeConditionVariable(c)
#define WAIT(c, l) SleepConditionVariableSRW(c, l, INFINITE, 0)
#define SIGNAL(c) WakeConditionVariable(c)
#define BROADCAST(c) WakeAllConditionVariable(c)
#define THREAD_RET DWORD WINAPI
static uint64_t monotonic_ns(void) {
  static LARGE_INTEGER freq = {0};
  if (freq.QuadPart == 0) QueryPerformanceFrequency(&freq);
  LARGE_INTEGER now; QueryPerformanceCounter(&now);
  uint64_t q = (uint64_t)now.QuadPart / (uint64_t)freq.QuadPart;
  uint64_t r = (uint64_t)now.QuadPart % (uint64_t)freq.QuadPart;
  return q * 1000000000ULL + (r * 1000000000ULL) / (uint64_t)freq.QuadPart;
}
static int detect_cpus(void) { SYSTEM_INFO si; GetSystemInfo(&si); int n = (int)si.dwNumberOfProcessors; return n < 1 ? 1 : (n > 64 ? 64 : n); }
#else
#include <pthread.h>
#include <unistd.h>
typedef pthread_t th_t;
typedef pthread_mutex_t lock_t;
typedef pthread_cond_t cv_t;
#define LINIT(x) pthread_mutex_init(x, NULL)
#define LOCK(x) pthread_mutex_lock(x)
#define UNLOCK(x) pthread_mutex_unlock(x)
#define CVINIT(c) pthread_cond_init(c, NULL)
#define WAIT(c, l) pthread_cond_wait(c, l)
#define SIGNAL(c) pthread_cond_signal(c)
#define BROADCAST(c) pthread_cond_broadcast(c)
#define THREAD_RET void *
static uint64_t monotonic_ns(void) {
  struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts);
  return (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
}
static int detect_cpus(void) { long n = sysconf(_SC_NPROCESSORS_ONLN); return n < 1 ? 1 : (n > 64 ? 64 : (int)n); }
#endif

static const uint64_t FNV_OFFSET = 0xcbf29ce484222325ULL;
static const uint64_t FNV_PRIME = 1099511628211ULL;
static inline uint64_t fnv_mix(uint64_t h, uint64_t v) { return (h ^ v) * FNV_PRIME; }
static inline uint64_t burn(int64_t seed, int64_t iters) {
  uint64_t z = (uint64_t)seed + 0x9e3779b97f4a7c15ULL;
  for (int64_t i = 0; i < iters; i++) {
    z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
    z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
    z = z ^ (z >> 31);
  }
  return z;
}
static uint64_t hash_arr(const uint64_t *xs, int n) {
  uint64_t h = FNV_OFFSET; for (int i = 0; i < n; i++) h = fnv_mix(h, xs[i]); return h;
}
static int64_t *build_costs(int n, int64_t base_iters, int mode) {
  int64_t total = (int64_t)n * base_iters;
  int heavy_n = mode == 1 ? (n + 9) / 10 : (mode == 2 ? (n < 4 ? n : 4) : n);
  int light_n = n - heavy_n;
  int64_t heavy_total = mode == 1 ? (total * 55) / 100 : (mode == 2 ? (total * 75) / 100 : total);
  int64_t light_total = total - heavy_total;
  int64_t h_each = heavy_n > 0 ? heavy_total / heavy_n : 1;
  int64_t l_each = light_n > 0 ? light_total / light_n : 1;
  int64_t rem = total - (h_each * heavy_n + l_each * light_n);
  int64_t *out = (int64_t *)malloc((size_t)n * sizeof(int64_t));
  for (int i = 0; i < n; i++) {
    int64_t raw = i < heavy_n ? h_each : l_each;
    int64_t c = i == 0 ? raw + rem : raw;
    out[i] = c < 1 ? 1 : c;
  }
  return out;
}

typedef struct Pool {
  lock_t mu; cv_t wcv, dcv; int workers, pending, stop, mode;
  uint64_t gen; _Atomic int next_idx;
  int n, groups, inner_n; int64_t base_iters;
  const int64_t *costs; uint64_t *out;
  th_t threads[64];
} Pool;

static void pool_work(Pool *p) {
  int lim = p->mode == 0 ? p->n : p->groups;
  for (;;) {
    int i = atomic_fetch_add(&p->next_idx, 1);
    if (i >= lim) break;
    if (p->mode == 0) {
      p->out[i] = burn(i, p->costs[i]);
    } else {
      uint64_t sum = 0;
      for (int x = 0; x < p->inner_n; x++) sum += burn((int64_t)i * 1000 + x, p->base_iters);
      p->out[i] = sum;
    }
  }
}

static THREAD_RET worker_fn(void *arg) {
  Pool *p = (Pool *)arg; uint64_t seen = 0;
  for (;;) {
    LOCK(&p->mu);
    while (p->gen == seen && !p->stop) WAIT(&p->wcv, &p->mu);
    if (p->stop) { UNLOCK(&p->mu); return 0; }
    seen = p->gen;
    UNLOCK(&p->mu);
    pool_work(p);
    LOCK(&p->mu);
    if (--p->pending == 0) SIGNAL(&p->dcv);
    UNLOCK(&p->mu);
  }
}

static void run_job(Pool *p, int mode, int n, const int64_t *costs, int groups, int inner_n, int64_t base_iters, uint64_t *out) {
  LOCK(&p->mu);
  p->mode = mode; p->n = n; p->costs = costs; p->groups = groups; p->inner_n = inner_n; p->base_iters = base_iters; p->out = out;
  atomic_store(&p->next_idx, 0);
  p->pending = p->workers - 1; p->gen++;
  BROADCAST(&p->wcv);
  UNLOCK(&p->mu);
  pool_work(p);
  LOCK(&p->mu);
  while (p->pending > 0) WAIT(&p->dcv, &p->mu);
  UNLOCK(&p->mu);
}

int main(int argc, char **argv) {
  int warmup = argc > 1 ? atoi(argv[1]) : 1;
  int runs = argc > 2 ? atoi(argv[2]) : 3;
  int n = argc > 3 ? atoi(argv[3]) : 256;
  int64_t base_iters = argc > 4 ? atoll(argv[4]) : 64;
  int64_t *cu = build_costs(n, base_iters, 0);
  int64_t *cm = build_costs(n, base_iters, 1);
  int64_t *ch = build_costs(n, base_iters, 2);
  int groups = 16, inner_n = n / 16; if (inner_n < 16) inner_n = 16;
  uint64_t *out = (uint64_t *)malloc((size_t)(n > groups ? n : groups) * sizeof(uint64_t));

  Pool pool; memset(&pool, 0, sizeof(pool));
  LINIT(&pool.mu); CVINIT(&pool.wcv); CVINIT(&pool.dcv);
  pool.workers = detect_cpus();
  for (int k = 1; k < pool.workers; k++) {
#ifdef _WIN32
    pool.threads[k] = CreateThread(NULL, 0, worker_fn, &pool, 0, NULL);
#else
    pthread_create(&pool.threads[k], NULL, worker_fn, &pool);
#endif
  }

  uint64_t last = 0;
  for (int w = 0; w < warmup; w++) {
    run_job(&pool, 0, n, cu, groups, inner_n, base_iters, out); uint64_t h1 = hash_arr(out, n);
    run_job(&pool, 0, n, cm, groups, inner_n, base_iters, out); uint64_t h2 = hash_arr(out, n);
    run_job(&pool, 0, n, ch, groups, inner_n, base_iters, out); uint64_t h3 = hash_arr(out, n);
    run_job(&pool, 1, n, NULL, groups, inner_n, base_iters, out); uint64_t h4 = hash_arr(out, groups);
    last = fnv_mix(fnv_mix(fnv_mix(fnv_mix(FNV_OFFSET, h1), h2), h3), h4);
  }
  for (int r = 0; r < runs; r++) {
    uint64_t t0 = monotonic_ns();
    run_job(&pool, 0, n, cu, groups, inner_n, base_iters, out); uint64_t h1 = hash_arr(out, n);
    uint64_t t1 = monotonic_ns();
    run_job(&pool, 0, n, cm, groups, inner_n, base_iters, out); uint64_t h2 = hash_arr(out, n);
    uint64_t t2 = monotonic_ns();
    run_job(&pool, 0, n, ch, groups, inner_n, base_iters, out); uint64_t h3 = hash_arr(out, n);
    uint64_t t3 = monotonic_ns();
    run_job(&pool, 1, n, NULL, groups, inner_n, base_iters, out); uint64_t h4 = hash_arr(out, groups);
    uint64_t t4 = monotonic_ns();
    last = fnv_mix(fnv_mix(fnv_mix(fnv_mix(FNV_OFFSET, h1), h2), h3), h4);
    printf("PHASE_MS=uniform=%.6f\n", (double)(t1 - t0) / 1e6);
    printf("PHASE_MS=mod_skew=%.6f\n", (double)(t2 - t1) / 1e6);
    printf("PHASE_MS=heavy_skew=%.6f\n", (double)(t3 - t2) / 1e6);
    printf("PHASE_MS=nested=%.6f\n", (double)(t4 - t3) / 1e6);
    printf("RUN_MS=%.6f\n", (double)(t4 - t0) / 1e6);
  }
  LOCK(&pool.mu); pool.stop = 1; BROADCAST(&pool.wcv); UNLOCK(&pool.mu);
  for (int k = 1; k < pool.workers; k++) {
#ifdef _WIN32
    WaitForSingleObject(pool.threads[k], INFINITE); CloseHandle(pool.threads[k]);
#else
    pthread_join(pool.threads[k], NULL);
#endif
  }
  printf("CHECKSUM=%016llx\n", (unsigned long long)last);
  free(cu); free(cm); free(ch); free(out);
  return 0;
}
