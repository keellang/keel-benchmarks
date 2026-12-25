#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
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
static inline uint64_t sm64(uint64_t x) {
  uint64_t z = x + 0x9e3779b97f4a7c15ULL;
  z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
  z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
  return z ^ (z >> 31);
}

static uint64_t k_forward(const int64_t *a, const int64_t *b, int n) {
  uint64_t acc = 0; for (int i = 0; i < n; i++) acc += (uint64_t)(a[i] + b[i]); return acc;
}
static uint64_t k_reverse(const int64_t *a, const int64_t *b, int n) {
  uint64_t acc = 0; for (int i = n - 1; i >= 0; i--) acc += (uint64_t)(a[i] + b[i]); return acc;
}
static uint64_t k_stride2(const int64_t *a, const int64_t *b, int n) {
  uint64_t acc = 0; for (int i = 0; i < n; i += 2) acc += (uint64_t)(a[i] + b[i]); return acc;
}
static uint64_t k_offset(const int64_t *a, const int64_t *b, int n) {
  uint64_t acc = 0; for (int i = 0; i < n - 1; i++) acc += (uint64_t)(a[i + 1] - b[i]); return acc;
}
static uint64_t k_conditional(const int64_t *a, const int64_t *b, int n) {
  uint64_t acc = 0; for (int i = 0; i < n; i++) acc += (uint64_t)(a[i] > b[i] ? a[i] - b[i] : b[i] - a[i]); return acc;
}
static uint64_t k_flat2d(const int64_t *a, int rows, int cols) {
  uint64_t acc = 0;
  for (int r = 0; r < rows; r++) {
    int base = r * cols;
    for (int c = 0; c < cols; c++) acc += (uint64_t)a[base + c] * (uint64_t)(r + 1);
  }
  return acc;
}
static uint64_t k_simd_stream(const uint8_t *buf, int n) {
  uint64_t acc = 0;
  int off = 0;
#if defined(USE_SSE2)
  __m128i bias = _mm_set1_epi8(3);
  __m128i zero = _mm_setzero_si128();
  for (; off + 16 <= n; off += 16) {
    __m128i v = _mm_adds_epu8(_mm_loadu_si128((const __m128i *)(buf + off)), bias);
    __m128i s = _mm_sad_epu8(v, zero);
    acc += (uint64_t)_mm_cvtsi128_si64(s) + (uint64_t)_mm_cvtsi128_si64(_mm_srli_si128(s, 8));
  }
#elif defined(USE_NEON)
  uint8x16_t bias = vdupq_n_u8(3);
  for (; off + 16 <= n; off += 16) {
    uint8x16_t v = vqaddq_u8(vld1q_u8(buf + off), bias);
    acc += vaddlvq_u8(v);
  }
#else
  for (; off + 16 <= n; off += 16) {
    for (int k = 0; k < 16; k++) { int x = buf[off + k] + 3; acc += (uint64_t)(x > 255 ? 255 : x); }
  }
#endif
  return acc;
}

int main(int argc, char **argv) {
  int warmup = argc > 1 ? atoi(argv[1]) : 1;
  int runs = argc > 2 ? atoi(argv[2]) : 3;
  int n = argc > 3 ? atoi(argv[3]) : 65536;
  int reps = argc > 4 ? atoi(argv[4]) : 8;
  int cols = 64, rows = n / cols;
  int64_t *a = (int64_t *)malloc((size_t)n * sizeof(int64_t));
  int64_t *b = (int64_t *)malloc((size_t)n * sizeof(int64_t));
  uint8_t *sb = (uint8_t *)malloc((size_t)n);
  for (int i = 0; i < n; i++) {
    a[i] = (int64_t)(sm64(101ULL + (uint64_t)i) & 0xFFFFULL);
    b[i] = (int64_t)(sm64(202ULL + (uint64_t)i) & 0xFFFFULL);
    sb[i] = (uint8_t)(sm64((uint64_t)i) & 255ULL);
  }
  uint64_t last = 0;
  for (int w = 0; w < warmup; w++) {
    uint64_t s1 = 0, s2 = 0, s3 = 0, s4 = 0, s5 = 0, s6 = 0, s7 = 0;
    for (int k = 0; k < reps; k++) {
      s1 += k_forward(a, b, n); s2 += k_reverse(a, b, n); s3 += k_stride2(a, b, n);
      s4 += k_offset(a, b, n); s5 += k_conditional(a, b, n); s6 += k_flat2d(a, rows, cols);
      s7 += k_simd_stream(sb, n);
    }
    last = fnv_mix(fnv_mix(fnv_mix(fnv_mix(fnv_mix(fnv_mix(fnv_mix(FNV_OFFSET, s1), s2), s3), s4), s5), s6), s7);
  }
  for (int r = 0; r < runs; r++) {
    uint64_t s1 = 0, s2 = 0, s3 = 0, s4 = 0, s5 = 0, s6 = 0, s7 = 0;
    uint64_t t0 = monotonic_ns();
    for (int k = 0; k < reps; k++) s1 += k_forward(a, b, n);
    uint64_t t1 = monotonic_ns();
    for (int k = 0; k < reps; k++) s2 += k_reverse(a, b, n);
    uint64_t t2 = monotonic_ns();
    for (int k = 0; k < reps; k++) s3 += k_stride2(a, b, n);
    uint64_t t3 = monotonic_ns();
    for (int k = 0; k < reps; k++) s4 += k_offset(a, b, n);
    uint64_t t4 = monotonic_ns();
    for (int k = 0; k < reps; k++) s5 += k_conditional(a, b, n);
    uint64_t t5 = monotonic_ns();
    for (int k = 0; k < reps; k++) s6 += k_flat2d(a, rows, cols);
    uint64_t t6 = monotonic_ns();
    for (int k = 0; k < reps; k++) s7 += k_simd_stream(sb, n);
    uint64_t t7 = monotonic_ns();
    last = fnv_mix(fnv_mix(fnv_mix(fnv_mix(fnv_mix(fnv_mix(fnv_mix(FNV_OFFSET, s1), s2), s3), s4), s5), s6), s7);
    printf("PHASE_MS=forward=%.6f\n", (double)(t1 - t0) / 1e6);
    printf("PHASE_MS=reverse=%.6f\n", (double)(t2 - t1) / 1e6);
    printf("PHASE_MS=stride2=%.6f\n", (double)(t3 - t2) / 1e6);
    printf("PHASE_MS=offset=%.6f\n", (double)(t4 - t3) / 1e6);
    printf("PHASE_MS=conditional=%.6f\n", (double)(t5 - t4) / 1e6);
    printf("PHASE_MS=flat2d=%.6f\n", (double)(t6 - t5) / 1e6);
    printf("PHASE_MS=simd_stream=%.6f\n", (double)(t7 - t6) / 1e6);
    printf("RUN_MS=%.6f\n", (double)(t7 - t0) / 1e6);
  }
  printf("CHECKSUM=%016llx\n", (unsigned long long)last);
  free(a); free(b); free(sb);
  return 0;
}
