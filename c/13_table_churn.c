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

static inline uint64_t hash_i64(int64_t k) {
  uint64_t h = (FNV_OFFSET ^ 3ULL) * FNV_PRIME;
  uint64_t u = (uint64_t)k;
  for (int i = 0; i < 8; i++) h = (h ^ ((u >> (8 * i)) & 0xffULL)) * FNV_PRIME;
  return h;
}

static inline uint64_t hash_str(const char *s, size_t len) {
  uint64_t h = (FNV_OFFSET ^ 0x53ULL) * FNV_PRIME;
  uint64_t u = (uint64_t)len;
  for (int i = 0; i < 8; i++) h = (h ^ ((u >> (8 * i)) & 0xffULL)) * FNV_PRIME;
  for (size_t i = 0; i < len; i++) h = (h ^ (uint8_t)s[i]) * FNV_PRIME;
  return h;
}

// Insertion-ordered chained hash map for int64 -> int64 (matches Keel MutMap order semantics).
typedef struct IEntry {
  int64_t k, v;
  uint64_t h;
  struct IEntry *prev, *next, *bnext;
} IEntry;

typedef struct IMap {
  IEntry **buckets;
  size_t bcap, len;
  IEntry *head, *tail;
} IMap;

static void imap_init(IMap *m, size_t cap) {
  m->bcap = cap ? cap : 8;
  m->buckets = (IEntry **)calloc(m->bcap, sizeof(IEntry *));
  m->len = 0; m->head = m->tail = NULL;
}
static void imap_free(IMap *m) {
  IEntry *e = m->head;
  while (e) { IEntry *nx = e->next; free(e); e = nx; }
  free(m->buckets);
}
static void imap_rehash(IMap *m, size_t ncap) {
  IEntry **nb = (IEntry **)calloc(ncap, sizeof(IEntry *));
  size_t mask = ncap - 1;
  for (IEntry *e = m->head; e; e = e->next) {
    size_t idx = (size_t)e->h & mask;
    e->bnext = nb[idx]; nb[idx] = e;
  }
  free(m->buckets); m->buckets = nb; m->bcap = ncap;
}
static IEntry *imap_find(const IMap *m, int64_t k, uint64_t h) {
  for (IEntry *e = m->buckets[(size_t)h & (m->bcap - 1)]; e; e = e->bnext)
    if (e->h == h && e->k == k) return e;
  return NULL;
}
static void imap_insert(IMap *m, int64_t k, int64_t v) {
  uint64_t h = hash_i64(k);
  IEntry *f = imap_find(m, k, h);
  if (f) { f->v = v; return; }
  if ((m->len + 1) * 4 >= m->bcap * 3) imap_rehash(m, m->bcap * 2);
  IEntry *e = (IEntry *)malloc(sizeof(IEntry));
  e->k = k; e->v = v; e->h = h;
  e->prev = m->tail; e->next = NULL;
  if (m->tail) m->tail->next = e; else m->head = e;
  m->tail = e;
  size_t idx = (size_t)h & (m->bcap - 1);
  e->bnext = m->buckets[idx]; m->buckets[idx] = e;
  m->len++;
}
static int imap_remove(IMap *m, int64_t k, int64_t *out) {
  uint64_t h = hash_i64(k);
  size_t idx = (size_t)h & (m->bcap - 1);
  IEntry *prev = NULL, *cur = m->buckets[idx];
  while (cur) {
    if (cur->h == h && cur->k == k) {
      if (prev) prev->bnext = cur->bnext; else m->buckets[idx] = cur->bnext;
      if (cur->prev) cur->prev->next = cur->next; else m->head = cur->next;
      if (cur->next) cur->next->prev = cur->prev; else m->tail = cur->prev;
      *out = cur->v;
      free(cur);
      m->len--;
      return 1;
    }
    prev = cur; cur = cur->bnext;
  }
  return 0;
}
static IMap imap_clone(const IMap *src) {
  IMap dst; imap_init(&dst, src->bcap);
  for (IEntry *e = src->head; e; e = e->next) imap_insert(&dst, e->k, e->v);
  return dst;
}

typedef struct SEntry { char *k; size_t klen; int64_t v; uint64_t h; struct SEntry *bnext, *next; } SEntry;
typedef struct SMap { SEntry **buckets; size_t bcap, len; SEntry *head; } SMap;

static void smap_insert(SMap *m, const char *k, size_t len, int64_t v) {
  if (!m->buckets) { m->bcap = 8; m->buckets = (SEntry **)calloc(m->bcap, sizeof(SEntry *)); }
  if ((m->len + 1) * 4 >= m->bcap * 3) {
    size_t ncap = m->bcap * 2;
    SEntry **nb = (SEntry **)calloc(ncap, sizeof(SEntry *));
    for (SEntry *e = m->head; e; e = e->next) { size_t ix = e->h & (ncap - 1); e->bnext = nb[ix]; nb[ix] = e; }
    free(m->buckets); m->buckets = nb; m->bcap = ncap;
  }
  uint64_t h = hash_str(k, len);
  size_t ix = h & (m->bcap - 1);
  SEntry *e = (SEntry *)malloc(sizeof(SEntry));
  e->k = (char *)malloc(len + 1); memcpy(e->k, k, len + 1);
  e->klen = len; e->v = v; e->h = h;
  e->bnext = m->buckets[ix]; m->buckets[ix] = e;
  e->next = m->head; m->head = e; m->len++;
}
static int smap_get(const SMap *m, const char *k, size_t len, int64_t *out) {
  uint64_t h = hash_str(k, len);
  for (SEntry *e = m->buckets[h & (m->bcap - 1)]; e; e = e->bnext)
    if (e->h == h && e->klen == len && memcmp(e->k, k, len) == 0) { *out = e->v; return 1; }
  return 0;
}
static void smap_free(SMap *m) {
  SEntry *e = m->head; while (e) { SEntry *nx = e->next; free(e->k); free(e); e = nx; }
  free(m->buckets);
}

typedef struct KEntry { int64_t a, b, v; uint64_t h; struct KEntry *bnext, *next; } KEntry;
typedef struct KMap { KEntry **buckets; size_t bcap, len; KEntry *head; } KMap;

static uint64_t hash_pair(int64_t a, int64_t b) { return hash_i64(a) ^ (hash_i64(b) * 1099511628211ULL); }
static void kmap_insert(KMap *m, int64_t a, int64_t b, int64_t v) {
  if (!m->buckets) { m->bcap = 8; m->buckets = (KEntry **)calloc(m->bcap, sizeof(KEntry *)); }
  if ((m->len + 1) * 4 >= m->bcap * 3) {
    size_t ncap = m->bcap * 2;
    KEntry **nb = (KEntry **)calloc(ncap, sizeof(KEntry *));
    for (KEntry *e = m->head; e; e = e->next) { size_t ix = e->h & (ncap - 1); e->bnext = nb[ix]; nb[ix] = e; }
    free(m->buckets); m->buckets = nb; m->bcap = ncap;
  }
  uint64_t h = hash_pair(a, b);
  size_t ix = h & (m->bcap - 1);
  KEntry *e = (KEntry *)malloc(sizeof(KEntry));
  e->a = a; e->b = b; e->v = v; e->h = h;
  e->bnext = m->buckets[ix]; m->buckets[ix] = e;
  e->next = m->head; m->head = e; m->len++;
}
static int kmap_get(const KMap *m, int64_t a, int64_t b, int64_t *out) {
  uint64_t h = hash_pair(a, b);
  for (KEntry *e = m->buckets[h & (m->bcap - 1)]; e; e = e->bnext)
    if (e->h == h && e->a == a && e->b == b) { *out = e->v; return 1; }
  return 0;
}
static void kmap_free(KMap *m) {
  KEntry *e = m->head; while (e) { KEntry *nx = e->next; free(e); e = nx; }
  free(m->buckets);
}

static uint64_t churn_phase(int64_t n, int64_t ops) {
  IMap m; imap_init(&m, 8);
  for (int64_t i = 0; i < n; i++) imap_insert(&m, i, (int64_t)sm64((uint64_t)i));
  uint64_t h = FNV_OFFSET;
  int64_t next_key = n;
  for (int64_t step = 0; step < ops; step++) {
    int64_t rm_key = (int64_t)((sm64((uint64_t)step) & 0x7FFFFFFFULL) % (uint64_t)next_key);
    int64_t old = 0;
    if (imap_remove(&m, rm_key, &old)) h = fnv_mix(h, (uint64_t)old);
    else h = fnv_mix(h, (uint64_t)-1);
    imap_insert(&m, next_key, (int64_t)sm64((uint64_t)(next_key ^ step)));
    next_key++;
  }
  h = fnv_mix(h, m.len);
  for (IEntry *e = m.head; e; e = e->next) h = fnv_mix(fnv_mix(h, (uint64_t)e->k), (uint64_t)e->v);
  imap_free(&m);
  return h;
}

static uint64_t lookup_miss_phase(int64_t n, int64_t queries) {
  SMap m = {0};
  char buf[48];
  for (int64_t i = 0; i < n; i++) {
    int l = snprintf(buf, sizeof(buf), "key_%lld", (long long)i);
    smap_insert(&m, buf, (size_t)l, i * 17);
  }
  uint64_t h = FNV_OFFSET;
  for (int64_t q = 0; q < queries; q++) {
    int l = ((q & 1) == 0)
      ? snprintf(buf, sizeof(buf), "key_%lld", (long long)((sm64((uint64_t)q) & 0x7FFFFFFFULL) % (uint64_t)n))
      : snprintf(buf, sizeof(buf), "miss_%lld", (long long)q);
    int64_t v = 0;
    h = fnv_mix(h, smap_get(&m, buf, (size_t)l, &v) ? (uint64_t)v : 0x55ULL);
  }
  smap_free(&m);
  return h;
}

static uint64_t snapshot_cow_phase(int64_t n, int64_t mut_count) {
  IMap m; imap_init(&m, 8);
  for (int64_t i = 0; i < n; i++) imap_insert(&m, i, i * 31);
  uint64_t h = FNV_OFFSET;
  for (int64_t k = 0; k < mut_count; k++) {
    IMap snap = imap_clone(&m);
    int64_t target = (k * 37) % n;
    imap_insert(&m, target, k * 131);
    IEntry *e = imap_find(&snap, target, hash_i64(target));
    h = fnv_mix(h, e ? (uint64_t)e->v : (uint64_t)-7);
    imap_free(&snap);
  }
  IEntry *e0 = imap_find(&m, 0, hash_i64(0));
  if (e0) h = fnv_mix(h, (uint64_t)e0->v);
  imap_free(&m);
  return h;
}

typedef struct TEntry { int64_t a; char *s; size_t slen; int64_t v; uint64_t h; struct TEntry *bnext, *next; } TEntry;
typedef struct TMap { TEntry **buckets; size_t bcap, len; TEntry *head; } TMap;
static uint64_t hash_tup(int64_t a, const char *s, size_t len) { return hash_i64(a) ^ (hash_str(s, len) * 1099511628211ULL); }
static void tmap_insert(TMap *m, int64_t a, const char *s, size_t len, int64_t v) {
  if (!m->buckets) { m->bcap = 8; m->buckets = (TEntry **)calloc(m->bcap, sizeof(TEntry *)); }
  if ((m->len + 1) * 4 >= m->bcap * 3) {
    size_t ncap = m->bcap * 2;
    TEntry **nb = (TEntry **)calloc(ncap, sizeof(TEntry *));
    for (TEntry *e = m->head; e; e = e->next) { size_t ix = e->h & (ncap - 1); e->bnext = nb[ix]; nb[ix] = e; }
    free(m->buckets); m->buckets = nb; m->bcap = ncap;
  }
  uint64_t h = hash_tup(a, s, len);
  size_t ix = h & (m->bcap - 1);
  TEntry *e = (TEntry *)malloc(sizeof(TEntry));
  e->a = a; e->s = (char *)malloc(len + 1); memcpy(e->s, s, len + 1); e->slen = len; e->v = v; e->h = h;
  e->bnext = m->buckets[ix]; m->buckets[ix] = e; e->next = m->head; m->head = e; m->len++;
}
static int tmap_get(const TMap *m, int64_t a, const char *s, size_t len, int64_t *out) {
  uint64_t h = hash_tup(a, s, len);
  for (TEntry *e = m->buckets[h & (m->bcap - 1)]; e; e = e->bnext)
    if (e->h == h && e->a == a && e->slen == len && memcmp(e->s, s, len) == 0) { *out = e->v; return 1; }
  return 0;
}
static void tmap_free(TMap *m) {
  TEntry *e = m->head; while (e) { TEntry *nx = e->next; free(e->s); free(e); e = nx; }
  free(m->buckets);
}

static uint64_t nominal_and_tuple_phase(int64_t n) {
  TMap tm = {0}; KMap nm = {0}; char buf[48];
  for (int64_t i = 0; i < n; i++) {
    int l = snprintf(buf, sizeof(buf), "t_%lld", (long long)i);
    tmap_insert(&tm, i & 63, buf, (size_t)l, i);
    kmap_insert(&nm, i / 64, i % 64, i * 7);
  }
  uint64_t h = FNV_OFFSET;
  for (int64_t j = 0; j < n; j++) {
    int l = snprintf(buf, sizeof(buf), "t_%lld", (long long)j);
    int64_t v = 0;
    if (tmap_get(&tm, j & 63, buf, (size_t)l, &v)) h = fnv_mix(h, (uint64_t)v);
    if (kmap_get(&nm, j / 64, j % 64, &v)) h = fnv_mix(h, (uint64_t)v);
  }
  tmap_free(&tm); kmap_free(&nm);
  return h;
}

int main(int argc, char **argv) {
  int warmup = argc > 1 ? atoi(argv[1]) : 0;
  int runs = argc > 2 ? atoi(argv[2]) : 3;
  int64_t n = argc > 3 ? atoll(argv[3]) : 1024;
  int64_t ops = argc > 4 ? atoll(argv[4]) : 2048;
  int64_t cow_iters = argc > 5 ? atoll(argv[5]) : 8;
  int64_t nt_n = n > 1024 ? 1024 : n;
  uint64_t last = 0;
  for (int w = 0; w < warmup; w++) {
    uint64_t h1 = churn_phase(n, ops);
    uint64_t h2 = lookup_miss_phase(n, ops);
    uint64_t h3 = snapshot_cow_phase(n, cow_iters);
    uint64_t h4 = nominal_and_tuple_phase(nt_n);
    last = fnv_mix(fnv_mix(fnv_mix(h1, h2), h3), h4);
  }
  for (int r = 0; r < runs; r++) {
    uint64_t t0 = monotonic_ns();
    uint64_t h1 = churn_phase(n, ops);
    uint64_t t1 = monotonic_ns();
    uint64_t h2 = lookup_miss_phase(n, ops);
    uint64_t t2 = monotonic_ns();
    uint64_t h3 = snapshot_cow_phase(n, cow_iters);
    uint64_t t3 = monotonic_ns();
    uint64_t h4 = nominal_and_tuple_phase(nt_n);
    uint64_t t4 = monotonic_ns();
    last = fnv_mix(fnv_mix(fnv_mix(h1, h2), h3), h4);
    printf("PHASE_MS=churn=%.6f\n", (double)(t1 - t0) / 1e6);
    printf("PHASE_MS=lookup_miss=%.6f\n", (double)(t2 - t1) / 1e6);
    printf("PHASE_MS=snapshot_cow=%.6f\n", (double)(t3 - t2) / 1e6);
    printf("PHASE_MS=nom_tuple=%.6f\n", (double)(t4 - t3) / 1e6);
    printf("RUN_MS=%.6f\n", (double)(t4 - t0) / 1e6);
  }
  printf("CHECKSUM=%016llx\n", (unsigned long long)last);
  return 0;
}
