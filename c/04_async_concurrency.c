#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>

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
static th_t thread_start(LPTHREAD_START_ROUTINE fn, void *arg) {
  return CreateThread(NULL, 0, fn, arg, 0, NULL);
}
static void thread_join(th_t t) {
  WaitForSingleObject(t, INFINITE);
  CloseHandle(t);
}
static double monotonic_ms(void) {
  static LARGE_INTEGER freq = {0};
  if (freq.QuadPart == 0) QueryPerformanceFrequency(&freq);
  LARGE_INTEGER now;
  QueryPerformanceCounter(&now);
  return (double)now.QuadPart * 1000.0 / (double)freq.QuadPart;
}
#else
#include <pthread.h>
#include <time.h>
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
static th_t thread_start(void *(*fn)(void *), void *arg) {
  pthread_t t;
  pthread_create(&t, NULL, fn, arg);
  return t;
}
static void thread_join(th_t t) { pthread_join(t, NULL); }
static double monotonic_ms(void) {
  struct timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return (double)ts.tv_sec * 1000.0 + (double)ts.tv_nsec / 1e6;
}
#endif

static uint64_t mix64(uint64_t x) {
  uint64_t z = x + 0x9e3779b97f4a7c15ULL;
  z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
  z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
  return z ^ (z >> 31);
}

#define CAP 64

typedef struct {
  lock_t mu;
  cv_t not_empty;
  cv_t not_full;
  uint64_t buf[CAP];
  int head;
  int tail;
  int len;
  int closed;
} chan_t;

typedef struct {
  chan_t *ch;
  lock_t *count_mu;
  uint64_t *total_count;
  _Atomic uint64_t *total_xor;
  _Atomic uint64_t *done_prods;
  uint64_t msgs_per_prod;
  uint64_t pid;
} worker_arg_t;

typedef struct {
  lock_t mu;
  cv_t start_cv;
  cv_t park_cv;
  cv_t cancel_cv;
  cv_t done_cv;
  int wave_gen;
  int parked;
  int cancelled_wave;
  int completed;
  int stop;
  _Atomic uint64_t *cancelled_total;
} cancel_pool_t;

static void chan_send(chan_t *ch, uint64_t v) {
  LOCK(&ch->mu);
  while (ch->len == CAP) WAIT(&ch->not_full, &ch->mu);
  ch->buf[ch->tail] = v;
  ch->tail = (ch->tail + 1) & (CAP - 1);
  ch->len++;
  SIGNAL(&ch->not_empty);
  UNLOCK(&ch->mu);
}

static void chan_close(chan_t *ch) {
  LOCK(&ch->mu);
  ch->closed = 1;
  BROADCAST(&ch->not_empty);
  UNLOCK(&ch->mu);
}

static int chan_recv(chan_t *ch, uint64_t *out) {
  LOCK(&ch->mu);
  while (ch->len == 0 && !ch->closed) WAIT(&ch->not_empty, &ch->mu);
  if (ch->len == 0) {
    UNLOCK(&ch->mu);
    return 0;
  }
  *out = ch->buf[ch->head];
  ch->head = (ch->head + 1) & (CAP - 1);
  ch->len--;
  SIGNAL(&ch->not_full);
  UNLOCK(&ch->mu);
  return 1;
}

static THREAD_RET prod_fn(void *vp) {
  worker_arg_t *a = (worker_arg_t *)vp;
  uint64_t base = a->pid * 1000000ULL;
  for (uint64_t i = 0; i < a->msgs_per_prod; i++) {
    chan_send(a->ch, mix64(base + i));
  }
  if (atomic_fetch_add_explicit(a->done_prods, 1, memory_order_acq_rel) + 1 == 4) {
    chan_close(a->ch);
  }
  return 0;
}

static THREAD_RET cons_fn(void *vp) {
  worker_arg_t *a = (worker_arg_t *)vp;
  uint64_t lx = 0, lc = 0, v = 0;
  while (chan_recv(a->ch, &v)) {
    lx ^= v;
    lc++;
    if ((lc & 15ULL) == 0ULL) {
      LOCK(a->count_mu);
      *a->total_count += 16ULL;
      UNLOCK(a->count_mu);
    }
  }
  uint64_t rem = lc & 15ULL;
  if (rem > 0) {
    LOCK(a->count_mu);
    *a->total_count += rem;
    UNLOCK(a->count_mu);
  }
  uint64_t cur = atomic_load_explicit(a->total_xor, memory_order_relaxed);
  while (!atomic_compare_exchange_weak_explicit(
      a->total_xor, &cur, cur ^ lx, memory_order_acq_rel, memory_order_relaxed)) {
  }
  return 0;
}

static THREAD_RET cancel_worker_fn(void *vp) {
  cancel_pool_t *p = (cancel_pool_t *)vp;
  int seen = 0;
  for (;;) {
    LOCK(&p->mu);
    while (p->wave_gen == seen && !p->stop) WAIT(&p->start_cv, &p->mu);
    if (p->stop) {
      UNLOCK(&p->mu);
      return 0;
    }
    seen = p->wave_gen;
    if (++p->parked == 2) SIGNAL(&p->park_cv);
    while (p->cancelled_wave != seen) WAIT(&p->cancel_cv, &p->mu);
    UNLOCK(&p->mu);

    atomic_fetch_add_explicit(p->cancelled_total, 1, memory_order_relaxed);

    LOCK(&p->mu);
    if (++p->completed == 2) SIGNAL(&p->done_cv);
    UNLOCK(&p->mu);
  }
}

static uint64_t run_once(uint64_t msgs_per_prod, int cancel_waves, cancel_pool_t *cpool) {
  chan_t ch = {0};
  LINIT(&ch.mu);
  CVINIT(&ch.not_empty);
  CVINIT(&ch.not_full);
  lock_t count_mu;
  LINIT(&count_mu);
  uint64_t total_count = 0;
  _Atomic uint64_t total_xor = 0;
  _Atomic uint64_t done_prods = 0;
  _Atomic uint64_t cancelled = 0;

  worker_arg_t pargs[4], cargs[4];
  th_t prods[4], cons[4];
  for (int i = 0; i < 4; i++) {
    pargs[i] = (worker_arg_t){&ch, &count_mu, &total_count, &total_xor, &done_prods, msgs_per_prod, (uint64_t)i};
    cargs[i] = (worker_arg_t){&ch, &count_mu, &total_count, &total_xor, &done_prods, msgs_per_prod, (uint64_t)i};
    prods[i] = thread_start(prod_fn, &pargs[i]);
    cons[i] = thread_start(cons_fn, &cargs[i]);
  }
  for (int i = 0; i < 4; i++) thread_join(prods[i]);
  for (int i = 0; i < 4; i++) thread_join(cons[i]);

  cpool->cancelled_total = &cancelled;
  for (int w = 0; w < cancel_waves; w++) {
    LOCK(&cpool->mu);
    cpool->parked = 0;
    cpool->completed = 0;
    int g = ++cpool->wave_gen;
    BROADCAST(&cpool->start_cv);
    while (cpool->parked < 2) WAIT(&cpool->park_cv, &cpool->mu);
    cpool->cancelled_wave = g;
    BROADCAST(&cpool->cancel_cv);
    while (cpool->completed < 2) WAIT(&cpool->done_cv, &cpool->mu);
    UNLOCK(&cpool->mu);
  }

  return atomic_load(&total_xor) ^ mix64(total_count) ^ mix64(atomic_load(&cancelled) * 997ULL);
}

int main(int argc, char **argv) {
  int warmup = argc > 1 ? atoi(argv[1]) : 1;
  int runs = argc > 2 ? atoi(argv[2]) : 3;
  uint64_t msgs_per_prod = argc > 3 ? strtoull(argv[3], NULL, 10) : 5000ULL;
  int cancel_waves = argc > 4 ? atoi(argv[4]) : 100;

  cancel_pool_t cpool = {0};
  LINIT(&cpool.mu);
  CVINIT(&cpool.start_cv);
  CVINIT(&cpool.park_cv);
  CVINIT(&cpool.cancel_cv);
  CVINIT(&cpool.done_cv);
  th_t cw1 = thread_start(cancel_worker_fn, &cpool);
  th_t cw2 = thread_start(cancel_worker_fn, &cpool);

  uint64_t last = 0;
  for (int w = 0; w < warmup; w++) last = run_once(msgs_per_prod, cancel_waves, &cpool);
  for (int r = 0; r < runs; r++) {
    double t0 = monotonic_ms();
    last = run_once(msgs_per_prod, cancel_waves, &cpool);
    printf("RUN_MS=%.6f\n", monotonic_ms() - t0);
  }

  LOCK(&cpool.mu);
  cpool.stop = 1;
  BROADCAST(&cpool.start_cv);
  UNLOCK(&cpool.mu);
  thread_join(cw1);
  thread_join(cw2);

  printf("CHECKSUM=%016llx\n", (unsigned long long)last);
  return 0;
}
