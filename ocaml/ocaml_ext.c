#include <caml/alloc.h>
#include <caml/memory.h>
#include <caml/mlvalues.h>
#include <stdint.h>
#include <string.h>
#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#else
#include <time.h>
#endif
#if defined(__SSE2__)
#include <emmintrin.h>
#endif
#if defined(__ARM_NEON) || defined(__ARM_NEON__)
#include <arm_neon.h>
#endif
CAMLprim value caml_keel_monotonic_ns(value unit) {
  CAMLparam1(unit);
#ifdef _WIN32
  static LARGE_INTEGER frequency;
  static int initialized = 0;
  LARGE_INTEGER counter;
  if (!initialized) { QueryPerformanceFrequency(&frequency); initialized = 1; }
  QueryPerformanceCounter(&counter);
  uint64_t ns = (uint64_t)((long double)counter.QuadPart * 1000000000.0L / (long double)frequency.QuadPart);
#else
  struct timespec ts; clock_gettime(CLOCK_MONOTONIC, &ts);
  uint64_t ns = (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
#endif
  CAMLreturn(caml_copy_int64((int64_t)ns));
}
static uint64_t sm64(uint64_t x) {
  uint64_t z = x + UINT64_C(0x9e3779b97f4a7c15);
  z = (z ^ (z >> 30)) * UINT64_C(0xbf58476d1ce4e5b9);
  z = (z ^ (z >> 27)) * UINT64_C(0x94d049bb133111eb);
  return z ^ (z >> 31);
}
CAMLprim value caml_keel_simd_ck(value cv, value rv) {
  CAMLparam2(cv, rv);
  const uint64_t c = (uint64_t)Int64_val(cv);
  const uint64_t rounds = (uint64_t)Int64_val(rv);
  uint64_t a = sm64(c * 2 + 1), b = sm64(c * 2 + 2);
  double xv = 0.5 + (double)(c % 17) * 0.125, yv = 1.0 + (double)(c % 13) * 0.25;
#if defined(__SSE2__)
  __m128d xy = _mm_set_pd(yv, xv);
  const __m128d mul = _mm_set_pd(0.9998779296875, 1.0001220703125);
  const __m128d add = _mm_set_pd(-0.00390625, 0.0078125);
  for (uint64_t r = 0; r < rounds; ++r) { a = (a + UINT64_C(0x9e3779b97f4a7c15)) ^ r; b = (b + UINT64_C(0x517cc1b727220a95)) ^ (r * 3 + 1); xy = _mm_add_pd(_mm_mul_pd(xy, mul), add); }
  double out[2]; _mm_storeu_pd(out, xy); xv = out[0]; yv = out[1];
#elif defined(__ARM_NEON) || defined(__ARM_NEON__)
  float64x2_t xy = {xv, yv}, mul = {1.0001220703125, 0.9998779296875}, add = {0.0078125, -0.00390625};
  for (uint64_t r = 0; r < rounds; ++r) { a = (a + UINT64_C(0x9e3779b97f4a7c15)) ^ r; b = (b + UINT64_C(0x517cc1b727220a95)) ^ (r * 3 + 1); xy = vaddq_f64(vmulq_f64(xy, mul), add); }
  xv = vgetq_lane_f64(xy, 0); yv = vgetq_lane_f64(xy, 1);
#else
  for (uint64_t r = 0; r < rounds; ++r) { a = (a + UINT64_C(0x9e3779b97f4a7c15)) ^ r; b = (b + UINT64_C(0x517cc1b727220a95)) ^ (r * 3 + 1); xv = xv * 1.0001220703125 + 0.0078125; yv = yv * 0.9998779296875 - 0.00390625; }
#endif
  uint64_t bx, by; memcpy(&bx, &xv, sizeof bx); memcpy(&by, &yv, sizeof by);
  CAMLreturn(caml_copy_int64((int64_t)sm64(a ^ b ^ bx ^ by ^ c)));
}