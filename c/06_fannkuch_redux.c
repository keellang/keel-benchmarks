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
  LARGE_INTEGER now;
  QueryPerformanceCounter(&now);
  uint64_t q = (uint64_t)now.QuadPart / (uint64_t)freq.QuadPart;
  uint64_t r = (uint64_t)now.QuadPart % (uint64_t)freq.QuadPart;
  return q * 1000000000ULL + (r * 1000000000ULL) / (uint64_t)freq.QuadPart;
}
#else
static uint64_t monotonic_ns(void) {
  struct timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
}
#endif

static uint64_t fannkuch(int n) {
  int p[32], q[32], s[32];
  for (int i = 0; i < n; i++) p[i] = q[i] = s[i] = i;
  int sign = 1, max_flips = 0, sum = 0;
  for (;;) {
    int q0 = p[0];
    if (q0 != 0) {
      for (int k = 1; k < n; k++) q[k] = p[k];
      int flips = 1;
      for (;;) {
        int qq = q[q0];
        if (qq == 0) {
          sum += sign * flips;
          if (flips > max_flips) max_flips = flips;
          break;
        }
        q[q0] = q0;
        if (q0 >= 3) {
          int lo = 1, hi = q0 - 1;
          while (lo < hi) {
            int t = q[lo]; q[lo] = q[hi]; q[hi] = t;
            lo++; hi--;
          }
        }
        q0 = qq;
        flips++;
      }
    }
    if (sign == 1) {
      int t = p[1]; p[1] = p[0]; p[0] = t;
      sign = -1;
    } else {
      int t = p[1]; p[1] = p[2]; p[2] = t;
      sign = 1;
      int idx = 2;
      for (; idx < n; idx++) {
        int sx = s[idx];
        if (sx != 0) { s[idx] = sx - 1; break; }
        if (idx == n - 1) goto done;
        s[idx] = idx;
        int t0 = p[0];
        for (int m = 0; m <= idx; m++) p[m] = p[m + 1];
        p[idx + 1] = t0;
      }
    }
  }
done:
  return ((uint64_t)(uint32_t)sum) | (((uint64_t)(uint32_t)max_flips) << 32);
}

int main(int argc, char **argv) {
  int warmup = argc > 1 ? atoi(argv[1]) : 1;
  int reps = argc > 2 ? atoi(argv[2]) : 5;
  int n = argc > 3 ? atoi(argv[3]) : 9;
  uint64_t last = 0;
  for (int w = 0; w < warmup; w++) last = fannkuch(n);
  for (int r = 0; r < reps; r++) {
    uint64_t t0 = monotonic_ns();
    last = fannkuch(n);
    uint64_t t1 = monotonic_ns();
    printf("RUN_MS=%.6f\n", (double)(t1 - t0) / 1e6);
  }
  printf("CHECKSUM=%016llx\n", (unsigned long long)last);
  return 0;
}
