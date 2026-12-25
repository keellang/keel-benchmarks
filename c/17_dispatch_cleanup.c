#include <setjmp.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
static uint64_t monotonic_ns(void) {
  static LARGE_INTEGER freq = {0};
  if (freq.QuadPart == 0) QueryPerformanceFrequency(&freq);
  LARGE_INTEGER now; QueryPerformanceCounter(&now);
  uint64_t q = (uint64_t)now.QuadPart / (uint64_t)freq.QuadPart;
  uint64_t r = (uint64_t)now.QuadPart % (uint64_t)freq.QuadPart;
  return q * 1000000000ULL + (r * 1000000000ULL) / (uint64_t)freq.QuadPart;
}
#else
static uint64_t monotonic_ns(void) {
  struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts);
  return (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
}
#endif

static const uint64_t FNV_OFFSET = 0xcbf29ce484222325ULL;
static const uint64_t FNV_PRIME = 1099511628211ULL;
static inline uint64_t fnv_mix(uint64_t h, uint64_t v) { return (h ^ v) * FNV_PRIME; }

static inline uint64_t direct_step(uint64_t x, uint64_t k) { return x * (k + 3ULL) + (x >> 2) ^ (k * 17ULL); }
static uint64_t phase_direct(int n) {
  uint64_t acc = 17; for (int i = 0; i < n; i++) acc = direct_step(acc, (uint64_t)i); return acc;
}

typedef struct { uint64_t (*fn)(void *, uint64_t); uint64_t bias; } Cl1;
static uint64_t cl1_call(void *env, uint64_t x) { uint64_t b = *(uint64_t *)env; return x * 3ULL + b ^ (x >> 1); }
static uint64_t phase_closure(int n) {
  uint64_t bias = 11ULL * 7ULL + 3ULL;
  Cl1 c = {cl1_call, bias};
  uint64_t acc = 17; for (int i = 0; i < n; i++) acc = c.fn(&c.bias, acc + (uint64_t)(i & 255));
  return acc;
}

static uint64_t mf0(uint64_t a, uint64_t b) { return a + b * 3ULL; }
static uint64_t mf1(uint64_t a, uint64_t b) { return (a ^ b) * 5ULL + 1ULL; }
static uint64_t mf2(uint64_t a, uint64_t b) { return a - b + (a >> 3); }
static uint64_t mf3(uint64_t a, uint64_t b) { return (a * 7ULL) ^ (b + 13ULL); }
static uint64_t mf4(uint64_t a, uint64_t b) { return (a + 19ULL) ^ (b * 11ULL); }
static uint64_t mf5(uint64_t a, uint64_t b) { return (a + (b >> 1)) * 9ULL; }
static uint64_t mf6(uint64_t a, uint64_t b) { return (a ^ (b << 2)) + 29ULL; }
static uint64_t mf7(uint64_t a, uint64_t b) { return a * 13ULL - b * 2ULL; }
static uint64_t phase_megamorphic(int n) {
  uint64_t (*tbl[8])(uint64_t, uint64_t) = {mf0, mf1, mf2, mf3, mf4, mf5, mf6, mf7};
  uint64_t acc = 17; for (int i = 0; i < n; i++) acc = tbl[i & 7](acc, (uint64_t)i); return acc;
}

__attribute__((noinline))
static uint64_t cleanup_work(uint64_t x, int do_panic, volatile int64_t *counter, jmp_buf *jb) {
  (*counter)++;
  if (do_panic && jb) longjmp(*jb, 1);
  return x * 5ULL + 1ULL;
}
static uint64_t phase_cleanup(int n, int err_period) {
  volatile int64_t counter = 0;
  volatile int64_t errs = 0;
  volatile uint64_t acc = 17;
  for (int i = 0; i < n; i++) {
    if (err_period > 0 && (i % err_period) == 0) {
      jmp_buf jb;
      if (setjmp(jb) == 0) acc = cleanup_work(acc, 1, &counter, &jb);
      else { errs = errs + 1; acc = acc + (uint64_t)i; }
    } else {
      acc = cleanup_work(acc, 0, &counter, NULL);
    }
  }
  return fnv_mix(fnv_mix(acc, (uint64_t)counter), (uint64_t)errs);
}

static uint64_t odd_f(int n, uint64_t k1, uint64_t k2);
static uint64_t even_f(int n, uint64_t k1, uint64_t k2) { return n == 0 ? k1 : odd_f(n - 1, k1, k2) + (uint64_t)n; }
static uint64_t odd_f(int n, uint64_t k1, uint64_t k2) { return n == 0 ? k2 : even_f(n - 1, k1, k2) ^ (uint64_t)n; }
static uint64_t phase_mutual(int iters) {
  uint64_t acc = 0;
  for (int i = 0; i < iters; i++) {
    uint64_t s = (uint64_t)(i & 63);
    acc = fnv_mix(acc, even_f(120, s + 3ULL, s * 5ULL) + odd_f(119, s + 3ULL, s * 5ULL));
  }
  return acc;
}

int main(int argc, char **argv) {
  int warmup = argc > 1 ? atoi(argv[1]) : 1;
  int runs = argc > 2 ? atoi(argv[2]) : 3;
  int n = argc > 3 ? atoi(argv[3]) : 50000;
  int err_n = n / 10, mut_iters = n / 50;
  uint64_t last = 0;
  for (int w = 0; w < warmup; w++) {
    uint64_t h1 = phase_direct(n), h2 = phase_closure(n), h3 = phase_megamorphic(n);
    uint64_t h4 = phase_cleanup(err_n, 100), h5 = phase_mutual(mut_iters);
    last = fnv_mix(fnv_mix(fnv_mix(fnv_mix(fnv_mix(FNV_OFFSET, h1), h2), h3), h4), h5);
  }
  for (int r = 0; r < runs; r++) {
    uint64_t t0 = monotonic_ns(); uint64_t h1 = phase_direct(n);
    uint64_t t1 = monotonic_ns(); uint64_t h2 = phase_closure(n);
    uint64_t t2 = monotonic_ns(); uint64_t h3 = phase_megamorphic(n);
    uint64_t t3 = monotonic_ns(); uint64_t h4 = phase_cleanup(err_n, 100);
    uint64_t t4 = monotonic_ns(); uint64_t h5 = phase_mutual(mut_iters);
    uint64_t t5 = monotonic_ns();
    last = fnv_mix(fnv_mix(fnv_mix(fnv_mix(fnv_mix(FNV_OFFSET, h1), h2), h3), h4), h5);
    printf("PHASE_MS=direct=%.6f\n", (double)(t1 - t0) / 1e6);
    printf("PHASE_MS=closure=%.6f\n", (double)(t2 - t1) / 1e6);
    printf("PHASE_MS=megamorphic=%.6f\n", (double)(t3 - t2) / 1e6);
    printf("PHASE_MS=cleanup=%.6f\n", (double)(t4 - t3) / 1e6);
    printf("PHASE_MS=mutual=%.6f\n", (double)(t5 - t4) / 1e6);
    printf("RUN_MS=%.6f\n", (double)(t5 - t0) / 1e6);
  }
  printf("CHECKSUM=%016llx\n", (unsigned long long)last);
  return 0;
}
