#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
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

static const uint64_t FNV_OFFSET = 14695981039346656037ULL;
static const uint64_t FNV_PRIME  = 1099511628211ULL;

static inline uint64_t fnv_mix(uint64_t h, uint64_t v) { return (h ^ v) * FNV_PRIME; }

static inline uint64_t xorshift64(uint64_t s) {
  s ^= s << 13;
  s ^= s >> 7;
  s ^= s << 17;
  return s;
}

static uint64_t run_sieve(int limit) {
  uint8_t *is_comp = (uint8_t *)calloc((size_t)(limit + 1), 1);
  for (int p = 2; p * p <= limit; p++) {
    if (!is_comp[p]) {
      for (int m = p * p; m <= limit; m += p) is_comp[m] = 1;
    }
  }
  uint64_t h = FNV_OFFSET, count = 0;
  for (int k = 2; k <= limit; k++) {
    if (!is_comp[k]) {
      count++;
      h = fnv_mix(h, (uint64_t)k);
    }
  }
  free(is_comp);
  return fnv_mix(h, count);
}

static uint64_t run_mergesort(int n) {
  int64_t *a = (int64_t *)malloc((size_t)n * sizeof(int64_t));
  int64_t *b = (int64_t *)malloc((size_t)n * sizeof(int64_t));
  uint64_t st = 0x123456789ABCDEFULL;
  for (int i = 0; i < n; i++) {
    st = xorshift64(st);
    a[i] = (int64_t)(st & 0x7FFFFFFFULL);
  }
  for (int width = 1; width < n; width *= 2) {
    for (int left = 0; left < n; left += width * 2) {
      int mid = left + width < n ? left + width : n;
      int right = left + width * 2 < n ? left + width * 2 : n;
      int p = left, q = mid, dst = left;
      while (p < mid && q < right) b[dst++] = (a[p] <= a[q]) ? a[p++] : a[q++];
      while (p < mid) b[dst++] = a[p++];
      while (q < right) b[dst++] = a[q++];
      memcpy(a + left, b + left, (size_t)(right - left) * sizeof(int64_t));
    }
  }
  uint64_t h = FNV_OFFSET;
  for (int j = 0; j < n; j++) {
    if (j > 0 && a[j - 1] > a[j]) abort();
    if ((j & 63) == 0) h = fnv_mix(h, (uint64_t)a[j]);
  }
  h = fnv_mix(h, (uint64_t)a[n - 1]);
  free(a); free(b);
  return h;
}

typedef struct {
  int64_t *k;
  int32_t *v;
  int len, cap;
} MinHeap;

static void heap_push(MinHeap *hp, int64_t key, int32_t val) {
  if (hp->len == hp->cap) {
    hp->cap = hp->cap ? hp->cap * 2 : 1024;
    hp->k = (int64_t *)realloc(hp->k, (size_t)hp->cap * sizeof(int64_t));
    hp->v = (int32_t *)realloc(hp->v, (size_t)hp->cap * sizeof(int32_t));
  }
  int idx = hp->len++;
  hp->k[idx] = key; hp->v[idx] = val;
  while (idx > 0) {
    int par = (idx - 1) >> 1;
    if (hp->k[par] <= hp->k[idx]) break;
    int64_t tk = hp->k[par]; hp->k[par] = hp->k[idx]; hp->k[idx] = tk;
    int32_t tv = hp->v[par]; hp->v[par] = hp->v[idx]; hp->v[idx] = tv;
    idx = par;
  }
}

static void heap_pop(MinHeap *hp, int64_t *out_k, int32_t *out_v) {
  *out_k = hp->k[0]; *out_v = hp->v[0];
  int len = --hp->len;
  if (len > 0) {
    hp->k[0] = hp->k[len]; hp->v[0] = hp->v[len];
    int idx = 0;
    for (;;) {
      int l = idx * 2 + 1;
      if (l >= len) break;
      int r = l + 1;
      int best = (r < len && hp->k[r] < hp->k[l]) ? r : l;
      if (hp->k[idx] <= hp->k[best]) break;
      int64_t tk = hp->k[idx]; hp->k[idx] = hp->k[best]; hp->k[best] = tk;
      int32_t tv = hp->v[idx]; hp->v[idx] = hp->v[best]; hp->v[best] = tv;
      idx = best;
    }
  }
}

static uint64_t run_dijkstra(int v_count) {
  const int deg = 6;
  int32_t *to = (int32_t *)malloc((size_t)(v_count * deg) * sizeof(int32_t));
  int64_t *wt = (int64_t *)malloc((size_t)(v_count * deg) * sizeof(int64_t));
  uint64_t st = 0x517CC1B727220A95ULL;
  for (int u = 0; u < v_count; u++) {
    for (int e = 0; e < deg; e++) {
      st = xorshift64(st);
      to[u * deg + e] = (int32_t)((st & 0x7FFFFFFFULL) % (uint64_t)v_count);
      st = xorshift64(st);
      wt[u * deg + e] = (int64_t)(((st & 0x7FFFFFFFULL) % 997ULL) + 1ULL);
    }
  }
  const int64_t INF = 1000000000000LL;
  int64_t *dist = (int64_t *)malloc((size_t)v_count * sizeof(int64_t));
  MinHeap hp = {0};
  uint64_t h = FNV_OFFSET;
  for (int s_idx = 0; s_idx < 4; s_idx++) {
    int src = (s_idx * (v_count / 4)) % v_count;
    for (int r = 0; r < v_count; r++) dist[r] = INF;
    dist[src] = 0;
    hp.len = 0;
    heap_push(&hp, 0, src);
    while (hp.len > 0) {
      int64_t d; int32_t cur;
      heap_pop(&hp, &d, &cur);
      if (d <= dist[cur]) {
        int base = cur * deg;
        for (int e = 0; e < deg; e++) {
          int32_t nxt = to[base + e];
          int64_t nd = d + wt[base + e];
          if (nd < dist[nxt]) {
            dist[nxt] = nd;
            heap_push(&hp, nd, nxt);
          }
        }
      }
    }
    for (int k = 0; k < v_count; k++) {
      if (dist[k] < INF) h = fnv_mix(h, (uint64_t)dist[k]);
    }
  }
  free(to); free(wt); free(dist); free(hp.k); free(hp.v);
  return h;
}

static uint64_t run_once(void) {
  return run_sieve(200000) ^ run_mergesort(65536) ^ run_dijkstra(2048);
}

int main(int argc, char **argv) {
  int warmup = argc > 1 ? atoi(argv[1]) : 1;
  int reps = argc > 2 ? atoi(argv[2]) : 5;
  uint64_t last = 0;
  for (int w = 0; w < warmup; w++) last = run_once();
  for (int r = 0; r < reps; r++) {
    uint64_t t0 = monotonic_ns();
    last = run_once();
    uint64_t t1 = monotonic_ns();
    printf("RUN_MS=%.6f\n", (double)(t1 - t0) / 1e6);
  }
  printf("CHECKSUM=%016llx\n", (unsigned long long)last);
  return 0;
}
