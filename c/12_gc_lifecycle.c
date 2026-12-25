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

static const uint64_t FNV_OFFSET = 0xcbf29ce484222325ULL;
static const uint64_t FNV_PRIME = 1099511628211ULL;
static inline uint64_t fnv_mix(uint64_t h, uint64_t v) { return (h ^ v) * FNV_PRIME; }
static inline uint64_t sm64(uint64_t x) {
  uint64_t z = x + 0x9e3779b97f4a7c15ULL;
  z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
  z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
  return z ^ (z >> 31);
}

typedef struct Blob { uint8_t *data; size_t len; } Blob;
typedef struct GraphNode { int64_t tag, a, b; Blob payload; struct GraphNode *next; } GraphNode;

static Blob make_blob(uint64_t seed, size_t size_bytes) {
  size_t n_words = size_bytes / 8;
  uint8_t *d = size_bytes ? (uint8_t *)malloc(size_bytes) : NULL;
  for (size_t i = 0; i < n_words; i++) {
    uint64_t v = sm64(seed * 131ULL + i);
    memcpy(d + i * 8, &v, 8);
  }
  return (Blob){d, n_words * 8};
}

static void free_node(GraphNode *n) {
  while (n) {
    GraphNode *nx = n->next;
    free(n->payload.data);
    free(n);
    n = nx;
  }
}

static GraphNode *make_chain(uint64_t seed, int depth, size_t blob_bytes) {
  GraphNode *cur = (GraphNode *)malloc(sizeof(GraphNode));
  cur->tag = (int64_t)(seed & 0xFFFFULL);
  cur->a = (int64_t)seed;
  cur->b = (int64_t)(seed * 3ULL);
  cur->payload = make_blob(seed, blob_bytes);
  cur->next = NULL;
  for (int d = 1; d < depth; d++) {
    uint64_t s = seed + (uint64_t)d * 17ULL;
    GraphNode *nn = (GraphNode *)malloc(sizeof(GraphNode));
    nn->tag = (int64_t)(s & 0xFFFFULL);
    nn->a = (int64_t)s;
    nn->b = d;
    nn->payload = make_blob(s, 64);
    nn->next = cur;
    cur = nn;
  }
  return cur;
}

static uint64_t hash_node(const GraphNode *n) {
  uint64_t h = FNV_OFFSET;
  while (n) {
    h = fnv_mix(h, (uint64_t)n->tag);
    h = fnv_mix(h, (uint64_t)n->a);
    h = fnv_mix(h, (uint64_t)n->payload.len);
    if (n->payload.len > 0) {
      h = fnv_mix(h, n->payload.data[0]);
      h = fnv_mix(h, n->payload.data[n->payload.len - 1]);
    }
    n = n->next;
  }
  return h;
}

static uint64_t survival_phase(int rounds, int items, int survive_pct, size_t blob_bytes) {
  const int ring_cap = 256;
  GraphNode *empty = (GraphNode *)calloc(1, sizeof(GraphNode));
  GraphNode **ring = (GraphNode **)malloc((size_t)ring_cap * sizeof(GraphNode *));
  for (int i = 0; i < ring_cap; i++) ring[i] = empty;
  int64_t keep_count = 0;
  uint64_t h = FNV_OFFSET;
  for (int r = 0; r < rounds; r++) {
    for (int i = 0; i < items; i++) {
      uint64_t seed = (uint64_t)r * 100003ULL + (uint64_t)i * 37ULL + (uint64_t)survive_pct;
      size_t bsz = ((i & 31) == 0) ? blob_bytes : 128;
      GraphNode *node = make_chain(seed, 4, bsz);
      if (((i * 29 + r * 13) % 100) < survive_pct) {
        int slot = (int)(keep_count & (ring_cap - 1));
        if (ring[slot] != empty) free_node(ring[slot]);
        ring[slot] = node;
        keep_count++;
      } else {
        h = fnv_mix(h, (uint64_t)node->tag ^ (uint64_t)node->payload.len);
        free_node(node);
      }
    }
    if ((r & 3) == 3) {
      for (int s = 0; s < ring_cap; s++) {
        if ((s & 1) == 0 && ring[s] != empty) { free_node(ring[s]); ring[s] = empty; }
      }
    }
  }
  for (int j = 0; j < ring_cap; j++) {
    h = fnv_mix(h, hash_node(ring[j]));
    if (ring[j] != empty) free_node(ring[j]);
  }
  free(ring);
  free(empty);
  return fnv_mix(h, (uint64_t)keep_count);
}

typedef struct Boxed { int64_t val, tag; } Boxed;

static uint64_t remset_phase(int arr_len, int mut_rounds) {
  Boxed **table = (Boxed **)malloc((size_t)arr_len * sizeof(Boxed *));
  for (int i = 0; i < arr_len; i++) {
    table[i] = (Boxed *)malloc(sizeof(Boxed));
    table[i]->val = i; table[i]->tag = i & 255;
  }
  for (int p = 0; p < 12; p++) {
    Blob tmp = make_blob((uint64_t)(p + 999), 4194304 / 16);
    if ((int64_t)tmp.len < 0) abort();
    free(tmp.data);
  }
  uint64_t h = FNV_OFFSET;
  for (int r = 0; r < mut_rounds; r++) {
    int i1 = (r * 997 + 17) % arr_len;
    int i2 = (r * 1301 + 53) % arr_len;
    free(table[i1]); table[i1] = (Boxed *)malloc(sizeof(Boxed)); table[i1]->val = r * 3 + 1; table[i1]->tag = i1 & 255;
    free(table[i2]); table[i2] = (Boxed *)malloc(sizeof(Boxed)); table[i2]->val = r * 5 + 2; table[i2]->tag = i2 & 255;
    for (int k = 0; k < 32; k++) {
      GraphNode *tr = make_chain((uint64_t)(r * 1000 + k), 2, 16384);
      h = fnv_mix(h, (uint64_t)tr->tag);
      free_node(tr);
    }
  }
  for (int s = 0; s < arr_len; s++) {
    h = fnv_mix(h, (uint64_t)(table[s]->val ^ table[s]->tag));
    free(table[s]);
  }
  free(table);
  return h;
}

static uint64_t fat_handle_phase(int churn_rounds) {
  Blob buf = make_blob(424242, 16384);
  const uint8_t *sl = buf.data + 512;
  const size_t sl_len = 4608 - 512;
  int64_t bias = (int64_t)sl[0] + 7;
  int64_t acc = 0;
  for (int r = 0; r < churn_rounds; r++) {
    int64_t *tmp = (int64_t *)malloc(64 * sizeof(int64_t));
    for (int j = 0; j < 64; j++) tmp[j] = ((int64_t)(r * 64 + j) * 3) + bias;
    acc += 64 + tmp[0];
    free(tmp);
  }
  uint64_t h = fnv_mix(FNV_OFFSET, (uint64_t)acc);
  for (size_t i = 0; i < sl_len; i += 8) h = fnv_mix(h, (uint64_t)sl[i] + i);
  free(buf.data);
  return h;
}

static uint64_t major_gc_wave_phase(int waves, int wave_blobs, size_t blob_bytes) {
  uint64_t h = FNV_OFFSET;
  for (int w = 0; w < waves; w++) {
    Blob *keep = (Blob *)malloc((size_t)wave_blobs * sizeof(Blob));
    for (int i = 0; i < wave_blobs; i++) keep[i] = make_blob((uint64_t)w * 10007ULL + (uint64_t)i, blob_bytes);
    for (int j = 0; j < wave_blobs; j++) {
      if (keep[j].len > 0) h = fnv_mix(h, keep[j].data[0] ^ keep[j].data[keep[j].len - 1] ^ keep[j].len);
      free(keep[j].data);
    }
    free(keep);
  }
  return h;
}

int main(int argc, char **argv) {
  int warmup = argc > 1 ? atoi(argv[1]) : 0;
  int runs = argc > 2 ? atoi(argv[2]) : 3;
  int rounds = argc > 3 ? atoi(argv[3]) : 12;
  int items = argc > 4 ? atoi(argv[4]) : 256;
  size_t blob_bytes = argc > 5 ? (size_t)strtoull(argv[5], NULL, 10) : 65536;
  int rem_len = argc > 6 ? atoi(argv[6]) : 16384;
  int major_waves = argc > 7 ? atoi(argv[7]) : 4;
  int wave_blobs = argc > 8 ? atoi(argv[8]) : 128;
  size_t wave_blob_bytes = argc > 9 ? (size_t)strtoull(argv[9], NULL, 10) : 131072;
  uint64_t last = 0;
  for (int w = 0; w < warmup; w++) {
    uint64_t h1 = survival_phase(rounds, items, 1, blob_bytes);
    uint64_t h2 = survival_phase(rounds, items, 25, blob_bytes);
    uint64_t h3 = survival_phase(rounds, items, 75, blob_bytes);
    uint64_t h4 = remset_phase(rem_len, 40);
    uint64_t h5 = fat_handle_phase(200);
    uint64_t h6 = major_gc_wave_phase(major_waves, wave_blobs, wave_blob_bytes);
    last = fnv_mix(fnv_mix(fnv_mix(fnv_mix(fnv_mix(h1, h2), h3), h4), h5), h6);
  }
  for (int r = 0; r < runs; r++) {
    uint64_t t0 = monotonic_ns();
    uint64_t h1 = survival_phase(rounds, items, 1, blob_bytes);
    uint64_t h2 = survival_phase(rounds, items, 25, blob_bytes);
    uint64_t h3 = survival_phase(rounds, items, 75, blob_bytes);
    uint64_t t1 = monotonic_ns();
    uint64_t h4 = remset_phase(rem_len, 40);
    uint64_t t2 = monotonic_ns();
    uint64_t h5 = fat_handle_phase(200);
    uint64_t t3 = monotonic_ns();
    uint64_t h6 = major_gc_wave_phase(major_waves, wave_blobs, wave_blob_bytes);
    uint64_t t4 = monotonic_ns();
    last = fnv_mix(fnv_mix(fnv_mix(fnv_mix(fnv_mix(h1, h2), h3), h4), h5), h6);
    printf("PHASE_MS=survival=%.6f\n", (double)(t1 - t0) / 1e6);
    printf("PHASE_MS=remset=%.6f\n", (double)(t2 - t1) / 1e6);
    printf("PHASE_MS=fat_handle=%.6f\n", (double)(t3 - t2) / 1e6);
    printf("PHASE_MS=major_waves=%.6f\n", (double)(t4 - t3) / 1e6);
    printf("RUN_MS=%.6f\n", (double)(t4 - t0) / 1e6);
  }
  printf("CHECKSUM=%016llx\n", (unsigned long long)last);
  return 0;
}
