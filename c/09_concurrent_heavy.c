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

static uint64_t splitmix64(uint64_t x) {
  uint64_t z = x + 0x9e3779b97f4a7c15ULL;
  z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
  z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
  return z ^ (z >> 31);
}

typedef struct {
  uint64_t q[256];
  int h, t, n, closed;
  lock_t l;
  cv_t ne, nf;
} chan_t;

static void chan_init(chan_t *c) {
  c->h = c->t = c->n = c->closed = 0;
  LINIT(&c->l);
  CVINIT(&c->ne);
  CVINIT(&c->nf);
}

static void chan_reset(chan_t *c) {
  c->h = c->t = c->n = c->closed = 0;
}

static void chan_put(chan_t *c, uint64_t v) {
  LOCK(&c->l);
  while (c->n == 256) WAIT(&c->nf, &c->l);
  c->q[c->t] = v;
  c->t = (c->t + 1) & 255;
  c->n++;
  SIGNAL(&c->ne);
  UNLOCK(&c->l);
}

static int chan_get(chan_t *c, uint64_t *v) {
  LOCK(&c->l);
  while (c->n == 0 && !c->closed) WAIT(&c->ne, &c->l);
  if (c->n == 0) {
    UNLOCK(&c->l);
    return 0;
  }
  *v = c->q[c->h];
  c->h = (c->h + 1) & 255;
  c->n--;
  SIGNAL(&c->nf);
  UNLOCK(&c->l);
  return 1;
}

static void chan_close(chan_t *c) {
  LOCK(&c->l);
  c->closed = 1;
  BROADCAST(&c->ne);
  UNLOCK(&c->l);
}

typedef struct {
  chan_t *c;
  int id;
  uint64_t m;
  _Atomic uint64_t *done;
} prod_arg_t;

typedef struct {
  chan_t *c;
  _Atomic uint64_t *ops;
  lock_t *al;
  uint64_t *ax;
  uint64_t *ac;
} cons_arg_t;

static THREAD_RET producer_fn(void *p) {
  prod_arg_t *x = (prod_arg_t *)p;
  for (uint64_t i = 0; i < x->m; i++) {
    chan_put(x->c, splitmix64((uint64_t)x->id * 1000000ULL + i));
  }
  if (atomic_fetch_add(x->done, 1) + 1 == 4) chan_close(x->c);
  return 0;
}

static THREAD_RET consumer_fn(void *p) {
  cons_arg_t *x = (cons_arg_t *)p;
  uint64_t bx = 0, bc = 0, v = 0;
  while (chan_get(x->c, &v)) {
    atomic_fetch_add(x->ops, 1);
    bx ^= v;
    if (++bc == 4) {
      LOCK(x->al);
      *x->ax ^= bx;
      *x->ac += 4;
      UNLOCK(x->al);
      bx = 0;
      bc = 0;
    }
  }
  if (bc > 0) {
    LOCK(x->al);
    *x->ax ^= bx;
    *x->ac += bc;
    UNLOCK(x->al);
  }
  return 0;
}

typedef struct WavePool {
  lock_t mu;
  cv_t start_cv;
  cv_t done_cv;
  uint64_t gen;
  uint64_t wave_idx;
  int pending;
  int stop;
  _Atomic uint64_t *wave_atomic;
  chan_t *wch;
} WavePool;

typedef struct {
  WavePool *pool;
  uint64_t tid;
} WaveSlot;

static THREAD_RET wave_worker_fn(void *vp) {
  WaveSlot *ws = (WaveSlot *)vp;
  WavePool *p = ws->pool;
  uint64_t seen = 0;
  for (;;) {
    LOCK(&p->mu);
    while (p->gen == seen && !p->stop) WAIT(&p->start_cv, &p->mu);
    if (p->stop) {
      UNLOCK(&p->mu);
      return 0;
    }
    seen = p->gen;
    uint64_t w = p->wave_idx;
    _Atomic uint64_t *wa = p->wave_atomic;
    chan_t *wch = p->wch;
    UNLOCK(&p->mu);

    for (int j = 0; j < 16; j++) atomic_fetch_add_explicit(wa, 1, memory_order_relaxed);
    chan_put(wch, splitmix64(w * 17ULL + ws->tid));

    LOCK(&p->mu);
    if (--p->pending == 0) SIGNAL(&p->done_cv);
    UNLOCK(&p->mu);
  }
}

static uint64_t run_once(uint64_t m, WavePool *wp) {
  chan_t c;
  chan_init(&c);
  _Atomic uint64_t done = 0, ops = 0, wave_atomic = 0;
  lock_t al;
  LINIT(&al);
  uint64_t ax = 0, ac = 0;
  prod_arg_t p[4];
  cons_arg_t z[4];
  th_t pt[4], ct[4];
  for (int i = 0; i < 4; i++) {
    p[i] = (prod_arg_t){&c, i, m, &done};
    z[i] = (cons_arg_t){&c, &ops, &al, &ax, &ac};
    pt[i] = thread_start(producer_fn, &p[i]);
    ct[i] = thread_start(consumer_fn, &z[i]);
  }
  for (int i = 0; i < 4; i++) {
    thread_join(pt[i]);
    thread_join(ct[i]);
  }

  uint64_t waves = (m / 250ULL) > 8ULL ? (m / 250ULL) : 8ULL;
  uint64_t wx = 0;
  chan_t wch;
  chan_init(&wch);
  for (uint64_t w = 0; w < waves; w++) {
    chan_reset(&wch);
    LOCK(&wp->mu);
    wp->wave_idx = w;
    wp->wave_atomic = &wave_atomic;
    wp->wch = &wch;
    wp->pending = 4;
    wp->gen++;
    BROADCAST(&wp->start_cv);
    UNLOCK(&wp->mu);

    for (int t = 0; t < 4; t++) {
      uint64_t v = 0;
      chan_get(&wch, &v);
      wx ^= v;
    }

    LOCK(&wp->mu);
    while (wp->pending > 0) WAIT(&wp->done_cv, &wp->mu);
    UNLOCK(&wp->mu);
  }
  return ax ^ wx ^ splitmix64(atomic_load(&ops)) ^ splitmix64(ac * 31ULL + atomic_load(&wave_atomic));
}

int main(int argc, char **argv) {
  int warmup = argc > 1 ? atoi(argv[1]) : 1;
  int runs = argc > 2 ? atoi(argv[2]) : 3;
  uint64_t m = argc > 3 ? strtoull(argv[3], NULL, 10) : 1000ULL;

  WavePool wp = {0};
  LINIT(&wp.mu);
  CVINIT(&wp.start_cv);
  CVINIT(&wp.done_cv);
  WaveSlot slots[4];
  th_t wth[4];
  for (int t = 0; t < 4; t++) {
    slots[t] = (WaveSlot){&wp, (uint64_t)t};
    wth[t] = thread_start(wave_worker_fn, &slots[t]);
  }

  uint64_t last = 0;
  for (int w = 0; w < warmup; w++) last = run_once(m, &wp);
  for (int r = 0; r < runs; r++) {
    double t0 = monotonic_ms();
    last = run_once(m, &wp);
    printf("RUN_MS=%.6f\n", monotonic_ms() - t0);
  }

  LOCK(&wp.mu);
  wp.stop = 1;
  BROADCAST(&wp.start_cv);
  UNLOCK(&wp.mu);
  for (int t = 0; t < 4; t++) thread_join(wth[t]);

  printf("CHECKSUM=%016llx\n", (unsigned long long)last);
  return 0;
}
