#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#if defined(__x86_64__) || defined(_M_X64)
#include <emmintrin.h>
#define USE_SSE2 1
#elif defined(__aarch64__) || defined(_M_ARM64)
#include <arm_neon.h>
#define USE_NEON 1
#endif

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
#endif

static inline uint64_t sm(uint64_t x) {
  uint64_t z = x + 0x9e3779b97f4a7c15ULL;
  z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
  z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
  return z ^ (z >> 31);
}

static inline uint64_t ck(int c, int rounds) {
  uint64_t a = sm((uint64_t)(c * 2 + 1));
  uint64_t b = sm((uint64_t)(c * 2 + 2));
  uint64_t u, v;
#if defined(USE_SSE2)
  __m128i iv = _mm_set_epi64x((long long)b, (long long)a);
  __m128i step = _mm_set_epi64x((long long)0x517cc1b727220a95ULL, (long long)0x9e3779b97f4a7c15ULL);
  __m128d fv = _mm_set_pd(1.0 + (c % 13) * 0.25, 0.5 + (c % 17) * 0.125);
  __m128d mul = _mm_set_pd(0.9998779296875, 1.0001220703125);
  __m128d add = _mm_set_pd(-0.00390625, 0.0078125);
  for (int r = 0; r < rounds; r++) {
    iv = _mm_xor_si128(_mm_add_epi64(iv, step), _mm_set_epi64x((long long)(r * 3 + 1), (long long)r));
    fv = _mm_add_pd(_mm_mul_pd(fv, mul), add);
  }
  uint64_t lanes[2];
  double dl[2];
  _mm_storeu_si128((__m128i *)lanes, iv);
  _mm_storeu_pd(dl, fv);
  a = lanes[0];
  b = lanes[1];
  memcpy(&u, &dl[0], 8);
  memcpy(&v, &dl[1], 8);
#elif defined(USE_NEON)
  uint64_t init_i[2] = {a, b};
  uint64_t step_i[2] = {0x9e3779b97f4a7c15ULL, 0x517cc1b727220a95ULL};
  double init_f[2] = {0.5 + (c % 17) * 0.125, 1.0 + (c % 13) * 0.25};
  double mul_f[2] = {1.0001220703125, 0.9998779296875};
  double add_f[2] = {0.0078125, -0.00390625};
  uint64x2_t iv = vld1q_u64(init_i);
  uint64x2_t step = vld1q_u64(step_i);
  float64x2_t fv = vld1q_f64(init_f);
  float64x2_t mul = vld1q_f64(mul_f);
  float64x2_t add = vld1q_f64(add_f);
  for (int r = 0; r < rounds; r++) {
    uint64_t mask_i[2] = {(uint64_t)r, (uint64_t)(r * 3 + 1)};
    iv = veorq_u64(vaddq_u64(iv, step), vld1q_u64(mask_i));
    fv = vaddq_f64(vmulq_f64(fv, mul), add);
  }
  uint64_t lanes[2];
  double dl[2];
  vst1q_u64(lanes, iv);
  vst1q_f64(dl, fv);
  a = lanes[0];
  b = lanes[1];
  memcpy(&u, &dl[0], 8);
  memcpy(&v, &dl[1], 8);
#else
  double x = 0.5 + (c % 17) * 0.125, y = 1.0 + (c % 13) * 0.25;
  for (int r = 0; r < rounds; r++) {
    a = (a + 0x9e3779b97f4a7c15ULL) ^ (uint64_t)r;
    b = (b + 0x517cc1b727220a95ULL) ^ (uint64_t)(r * 3 + 1);
    x = x * 1.0001220703125 + 0.0078125;
    y = y * 0.9998779296875 - 0.00390625;
  }
  memcpy(&u, &x, 8);
  memcpy(&v, &y, 8);
#endif
  return sm(a ^ b ^ u ^ v ^ (uint64_t)c);
}

static double tm_ms(void) {
#ifdef _WIN32
  static LARGE_INTEGER f = {0};
  if (f.QuadPart == 0) QueryPerformanceFrequency(&f);
  LARGE_INTEGER t;
  QueryPerformanceCounter(&t);
  return (double)t.QuadPart * 1000.0 / (double)f.QuadPart;
#else
  struct timespec t;
  clock_gettime(CLOCK_MONOTONIC, &t);
  return (double)t.tv_sec * 1000.0 + (double)t.tv_nsec / 1e6;
#endif
}

static int detect_cpus(void) {
  int w = 1;
#ifdef _WIN32
  SYSTEM_INFO si;
  GetSystemInfo(&si);
  if (si.dwNumberOfProcessors > 0) w = (int)si.dwNumberOfProcessors;
#else
  long cp = sysconf(_SC_NPROCESSORS_ONLN);
  if (cp > 0) w = (int)cp;
#endif
  if (w > 64) w = 64;
  if (w < 1) w = 1;
  return w;
}

typedef struct Pool {
  lock_t mu;
  cv_t work_cv;
  cv_t done_cv;
  int workers;
  int active_workers;
  int n;
  int rounds;
  uint64_t gen;
  int pending;
  int stop;
  uint64_t out[64];
  th_t threads[64];
} Pool;

typedef struct {
  Pool *pool;
  int idx;
} SlotArg;

static THREAD_RET worker_loop(void *arg) {
  SlotArg *sa = (SlotArg *)arg;
  Pool *p = sa->pool;
  int k = sa->idx;
  uint64_t seen = 0;
  for (;;) {
    LOCK(&p->mu);
    while (p->gen == seen && !p->stop) WAIT(&p->work_cv, &p->mu);
    if (p->stop) {
      UNLOCK(&p->mu);
      return 0;
    }
    seen = p->gen;
    int aw = p->active_workers;
    int n = p->n;
    int rounds = p->rounds;
    UNLOCK(&p->mu);

    uint64_t acc = 0;
    if (k < aw) {
      int lo = (int)((int64_t)n * k / aw);
      int hi = (int)((int64_t)n * (k + 1) / aw);
      for (int c = lo; c < hi; c++) acc ^= ck(c, rounds);
    }
    p->out[k] = acc;

    LOCK(&p->mu);
    if (--p->pending == 0) SIGNAL(&p->done_cv);
    UNLOCK(&p->mu);
  }
}

static uint64_t run_pool(Pool *p, int n, int rounds) {
  int aw = p->workers < n ? p->workers : n;
  if (aw < 1) aw = 1;
  if (p->workers <= 1) {
    uint64_t x = 0;
    for (int c = 0; c < n; c++) x ^= ck(c, rounds);
    return x;
  }
  LOCK(&p->mu);
  p->n = n;
  p->rounds = rounds;
  p->active_workers = aw;
  p->pending = p->workers - 1;
  p->gen++;
  BROADCAST(&p->work_cv);
  UNLOCK(&p->mu);

  int hi0 = (int)((int64_t)n / aw);
  uint64_t x = 0;
  for (int c = 0; c < hi0; c++) x ^= ck(c, rounds);
  p->out[0] = x;

  LOCK(&p->mu);
  while (p->pending > 0) WAIT(&p->done_cv, &p->mu);
  UNLOCK(&p->mu);

  uint64_t total = 0;
  for (int k = 0; k < aw; k++) total ^= p->out[k];
  return total;
}

int main(int ac, char **av) {
  int w = ac > 1 ? atoi(av[1]) : 1;
  int r = ac > 2 ? atoi(av[2]) : 3;
  int n = ac > 3 ? atoi(av[3]) : 128;
  int rounds = ac > 4 ? atoi(av[4]) : 256;

  Pool pool;
  memset(&pool, 0, sizeof(pool));
  LINIT(&pool.mu);
  CVINIT(&pool.work_cv);
  CVINIT(&pool.done_cv);
  pool.workers = detect_cpus();
  if (pool.workers > n && n > 0) pool.workers = n;
  if (pool.workers < 1) pool.workers = 1;

  SlotArg args[64];
  for (int k = 1; k < pool.workers; k++) {
    args[k] = (SlotArg){&pool, k};
#ifdef _WIN32
    pool.threads[k] = CreateThread(NULL, 0, worker_loop, &args[k], 0, NULL);
#else
    pthread_create(&pool.threads[k], NULL, worker_loop, &args[k]);
#endif
  }

  uint64_t z = 0;
  for (int i = 0; i < w; i++) z = run_pool(&pool, n, rounds);
  for (int i = 0; i < r; i++) {
    double t = tm_ms();
    z = run_pool(&pool, n, rounds);
    printf("RUN_MS=%.6f\n", tm_ms() - t);
  }

  LOCK(&pool.mu);
  pool.stop = 1;
  BROADCAST(&pool.work_cv);
  UNLOCK(&pool.mu);
  for (int k = 1; k < pool.workers; k++) {
#ifdef _WIN32
    WaitForSingleObject(pool.threads[k], INFINITE);
    CloseHandle(pool.threads[k]);
#else
    pthread_join(pool.threads[k], NULL);
#endif
  }

  printf("CHECKSUM=%016llx\n", (unsigned long long)z);
  return 0;
}
