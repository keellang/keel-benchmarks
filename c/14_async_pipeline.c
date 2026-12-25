#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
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
static th_t thread_start(LPTHREAD_START_ROUTINE fn, void *arg) { return CreateThread(NULL, 0, fn, arg, 0, NULL); }
static void thread_join(th_t t) { WaitForSingleObject(t, INFINITE); CloseHandle(t); }
static uint64_t monotonic_ns(void) {
  static LARGE_INTEGER freq = {0};
  if (freq.QuadPart == 0) QueryPerformanceFrequency(&freq);
  LARGE_INTEGER now; QueryPerformanceCounter(&now);
  uint64_t q = (uint64_t)now.QuadPart / (uint64_t)freq.QuadPart;
  uint64_t r = (uint64_t)now.QuadPart % (uint64_t)freq.QuadPart;
  return q * 1000000000ULL + (r * 1000000000ULL) / (uint64_t)freq.QuadPart;
}
#else
#include <pthread.h>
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
static th_t thread_start(void *(*fn)(void *), void *arg) { pthread_t t; pthread_create(&t, NULL, fn, arg); return t; }
static void thread_join(th_t t) { pthread_join(t, NULL); }
static uint64_t monotonic_ns(void) {
  struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts);
  return (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
}
#endif

static inline uint64_t sm64(uint64_t x) {
  uint64_t z = x + 0x9e3779b97f4a7c15ULL;
  z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
  z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
  return z ^ (z >> 31);
}

typedef struct { uint64_t *buf; size_t head, len, cap; int closed; lock_t l; cv_t ne, nf; } chan_t;
static void chan_init(chan_t *c, size_t cap) {
  c->cap = cap ? cap : 16; c->buf = (uint64_t *)malloc(c->cap * sizeof(uint64_t));
  c->head = c->len = 0; c->closed = 0; LINIT(&c->l); CVINIT(&c->ne); CVINIT(&c->nf);
}
static void chan_free(chan_t *c) { free(c->buf); }
static void chan_send(chan_t *c, uint64_t v) {
  LOCK(&c->l);
  if (c->len == c->cap) {
    size_t ncap = c->cap * 2;
    uint64_t *nb = (uint64_t *)malloc(ncap * sizeof(uint64_t));
    for (size_t i = 0; i < c->len; i++) nb[i] = c->buf[(c->head + i) % c->cap];
    free(c->buf); c->buf = nb; c->head = 0; c->cap = ncap;
  }
  c->buf[(c->head + c->len) % c->cap] = v;
  c->len++;
  SIGNAL(&c->ne);
  UNLOCK(&c->l);
}
static int chan_recv(chan_t *c, uint64_t *out) {
  LOCK(&c->l);
  while (c->len == 0 && !c->closed) WAIT(&c->ne, &c->l);
  if (c->len == 0) { UNLOCK(&c->l); return 0; }
  *out = c->buf[c->head]; c->head = (c->head + 1) % c->cap; c->len--;
  UNLOCK(&c->l);
  return 1;
}
static void chan_close(chan_t *c) { LOCK(&c->l); c->closed = 1; BROADCAST(&c->ne); UNLOCK(&c->l); }

typedef struct {
  chan_t *ch, *credits;
  int pid, num_prods, total_msgs;
  _Atomic int64_t *done_prods;
} prod_ctx;

typedef struct {
  chan_t *ch, *credits;
  int cid, slow_cons;
  _Atomic int64_t *recv_cnt;
  lock_t *sum_mu;
  uint64_t *recv_sum, *recv_sq;
} cons_ctx;

static THREAD_RET prod_fn(void *p) {
  prod_ctx *x = (prod_ctx *)p;
  for (int idx = x->pid; idx < x->total_msgs; idx += x->num_prods) {
    uint64_t tok = 0;
    if (!chan_recv(x->credits, &tok)) break;
    chan_send(x->ch, sm64((uint64_t)idx * 17ULL + 1ULL));
  }
  if (atomic_fetch_add(x->done_prods, 1) + 1 == x->num_prods) chan_close(x->ch);
  return 0;
}

static THREAD_RET cons_fn(void *p) {
  cons_ctx *x = (cons_ctx *)p;
  int64_t lc = 0; uint64_t ls = 0, lsq = 0, v = 0;
  while (chan_recv(x->ch, &v)) {
    uint64_t w = v;
    if (x->slow_cons && x->cid == 0) { for (int s = 0; s < 16; s++) w = sm64(w); }
    lc++; ls += v; lsq += v * v;
    if ((w & 1024ULL) == ~0ULL) abort();
    chan_send(x->credits, 1);
  }
  atomic_fetch_add(x->recv_cnt, lc);
  LOCK(x->sum_mu); *x->recv_sum += ls; *x->recv_sq += lsq; UNLOCK(x->sum_mu);
  return 0;
}

static uint64_t pipeline_phase(int np, int nc, int total, int window, int slow) {
  chan_t ch, credits; chan_init(&ch, (size_t)window + 16); chan_init(&credits, (size_t)window + 16);
  for (int i = 0; i < window; i++) chan_send(&credits, 1);
  _Atomic int64_t done = 0, cnt = 0;
  lock_t smu; LINIT(&smu); uint64_t sum = 0, sq = 0;
  prod_ctx *pc = (prod_ctx *)malloc((size_t)np * sizeof(prod_ctx));
  cons_ctx *cc = (cons_ctx *)malloc((size_t)nc * sizeof(cons_ctx));
  th_t *pt = (th_t *)malloc((size_t)np * sizeof(th_t));
  th_t *ct = (th_t *)malloc((size_t)nc * sizeof(th_t));
  for (int i = 0; i < np; i++) { pc[i] = (prod_ctx){&ch, &credits, i, np, total, &done}; pt[i] = thread_start(prod_fn, &pc[i]); }
  for (int i = 0; i < nc; i++) { cc[i] = (cons_ctx){&ch, &credits, i, slow, &cnt, &smu, &sum, &sq}; ct[i] = thread_start(cons_fn, &cc[i]); }
  for (int i = 0; i < np; i++) thread_join(pt[i]);
  for (int i = 0; i < nc; i++) thread_join(ct[i]);
  chan_close(&credits);
  int64_t got = atomic_load(&cnt);
  if (got != total) { fprintf(stderr, "count mismatch\n"); abort(); }
  free(pc); free(cc); free(pt); free(ct);
  chan_free(&ch); chan_free(&credits);
  return sm64((uint64_t)got) + sum + sq * 3ULL;
}

typedef struct { chan_t *gate; _Atomic int64_t *defers; } storm_ctx;
static THREAD_RET storm_fn(void *p) {
  storm_ctx *x = (storm_ctx *)p;
  uint64_t v = 0;
  (void)chan_recv(x->gate, &v);
  atomic_fetch_add(x->defers, 1);
  return 0;
}
static uint64_t cancel_storm_phase(int waves, int tpw) {
  _Atomic int64_t defers = 0;
  th_t *ts = (th_t *)malloc((size_t)tpw * sizeof(th_t));
  storm_ctx *sc = (storm_ctx *)malloc((size_t)tpw * sizeof(storm_ctx));
  for (int w = 0; w < waves; w++) {
    chan_t gate; chan_init(&gate, 8);
    for (int t = 0; t < tpw; t++) { sc[t] = (storm_ctx){&gate, &defers}; ts[t] = thread_start(storm_fn, &sc[t]); }
    chan_close(&gate);
    for (int t = 0; t < tpw; t++) thread_join(ts[t]);
    chan_free(&gate);
  }
  free(ts); free(sc);
  int64_t got = atomic_load(&defers);
  if (got != (int64_t)waves * tpw) abort();
  return sm64((uint64_t)got * 997ULL + (uint64_t)waves);
}

int main(int argc, char **argv) {
  int warmup = argc > 1 ? atoi(argv[1]) : 0;
  int runs = argc > 2 ? atoi(argv[2]) : 3;
  int total = argc > 3 ? atoi(argv[3]) : 4096;
  int window = argc > 4 ? atoi(argv[4]) : 64;
  int waves = argc > 5 ? atoi(argv[5]) : 50;
  uint64_t last = 0;
  for (int w = 0; w < warmup; w++) {
    uint64_t h1 = pipeline_phase(8, 8, total, window, 0);
    uint64_t h2 = pipeline_phase(8, 8, total / 2, window, 1);
    uint64_t h3 = cancel_storm_phase(waves, 8);
    last = sm64(h1) + sm64(h2) * 3ULL + h3;
  }
  for (int r = 0; r < runs; r++) {
    uint64_t t0 = monotonic_ns();
    uint64_t h1 = pipeline_phase(8, 8, total, window, 0);
    uint64_t t1 = monotonic_ns();
    uint64_t h2 = pipeline_phase(8, 8, total / 2, window, 1);
    uint64_t t2 = monotonic_ns();
    uint64_t h3 = cancel_storm_phase(waves, 8);
    uint64_t t3 = monotonic_ns();
    last = sm64(h1) + sm64(h2) * 3ULL + h3;
    printf("PHASE_MS=balanced=%.6f\n", (double)(t1 - t0) / 1e6);
    printf("PHASE_MS=slow_cons=%.6f\n", (double)(t2 - t1) / 1e6);
    printf("PHASE_MS=cancel_storm=%.6f\n", (double)(t3 - t2) / 1e6);
    printf("RUN_MS=%.6f\n", (double)(t3 - t0) / 1e6);
  }
  printf("CHECKSUM=%016llx\n", (unsigned long long)last);
  return 0;
}
