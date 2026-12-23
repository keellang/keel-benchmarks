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

typedef struct {
  uint8_t *data;
  size_t len;
  size_t cap;
} Buf;

static void buf_grow(Buf *b, size_t need) {
  if (b->len + need <= b->cap) return;
  size_t ncap = b->cap ? b->cap * 2 : 256;
  while (ncap < b->len + need) ncap *= 2;
  b->data = (uint8_t *)realloc(b->data, ncap);
  b->cap = ncap;
}

static inline void buf_push(Buf *b, uint8_t c) {
  if (b->len == b->cap) buf_grow(b, 1);
  b->data[b->len++] = c;
}

static void buf_push_mem(Buf *b, const char *s, size_t n) {
  buf_grow(b, n);
  memcpy(b->data + b->len, s, n);
  b->len += n;
}

static void buf_push_str(Buf *b, const char *s) {
  buf_push_mem(b, s, strlen(s));
}

typedef enum { J_NULL, J_BOOL, J_INT, J_STR, J_ARR, J_OBJ } JKind;

typedef struct Json Json;
typedef struct { char *k; size_t klen; Json *v; } JEntry;

struct Json {
  JKind kind;
  union {
    int b;
    int64_t i;
    struct { char *s; size_t len; } str;
    struct { Json **items; size_t len; size_t cap; } arr;
    struct { JEntry *entries; size_t len; size_t cap; } obj;
  } u;
};

static void json_free(Json *j) {
  if (!j) return;
  if (j->kind == J_STR) free(j->u.str.s);
  else if (j->kind == J_ARR) {
    for (size_t i = 0; i < j->u.arr.len; i++) json_free(j->u.arr.items[i]);
    free(j->u.arr.items);
  } else if (j->kind == J_OBJ) {
    for (size_t i = 0; i < j->u.obj.len; i++) {
      free(j->u.obj.entries[i].k);
      json_free(j->u.obj.entries[i].v);
    }
    free(j->u.obj.entries);
  }
  free(j);
}

typedef struct { const uint8_t *src; size_t len; size_t pos; } Parser;

static void skip_ws(Parser *p) {
  while (p->pos < p->len) {
    uint8_t c = p->src[p->pos];
    if (c == ' ' || c == '\t' || c == '\n' || c == '\r') p->pos++;
    else break;
  }
}

static char *parse_str(Parser *p, size_t *out_len) {
  p->pos++; // '"'
  Buf b = {NULL, 0, 0};
  while (p->pos < p->len) {
    uint8_t c = p->src[p->pos];
    if (c == '"') { p->pos++; break; }
    if (c == '\\') {
      p->pos++;
      uint8_t e = p->src[p->pos++];
      if (e == 'n') buf_push(&b, '\n');
      else if (e == 't') buf_push(&b, '\t');
      else if (e == 'r') buf_push(&b, '\r');
      else buf_push(&b, e);
    } else {
      buf_push(&b, c);
      p->pos++;
    }
  }
  *out_len = b.len;
  buf_push(&b, 0);
  for (size_t i = 0; i < b.len; ) {
    uint8_t c = b.data[i++];
    size_t need = c < 0x80 ? 0 : (c < 0xE0 ? 1 : (c < 0xF0 ? 2 : 3));
    if (need == 0 || i + need > b.len) { if (need) abort(); continue; }
    if ((c == 0xC0 || c == 0xC1 || c > 0xF4)) abort();
    for (size_t j = 0; j < need; j++) if ((b.data[i++] & 0xC0) != 0x80) abort();
  }
  return (char *)b.data;
}

static int64_t parse_int_val(Parser *p) {
  int neg = 0;
  if (p->pos < p->len && p->src[p->pos] == '-') { neg = 1; p->pos++; }
  uint64_t n = 0;
  while (p->pos < p->len) {
    uint8_t c = p->src[p->pos];
    if (c >= '0' && c <= '9') { n = n * 10ULL + (uint64_t)(c - '0'); p->pos++; }
    else break;
  }
  return neg ? (int64_t)(0ULL - n) : (int64_t)n;
}

static Json *parse_value(Parser *p) {
  skip_ws(p);
  uint8_t c = p->src[p->pos];
  Json *j = (Json *)calloc(1, sizeof(Json));
  if (c == '"') {
    j->kind = J_STR;
    j->u.str.s = parse_str(p, &j->u.str.len);
    return j;
  }
  if (c == '[') {
    j->kind = J_ARR;
    p->pos++;
    skip_ws(p);
    if (p->pos < p->len && p->src[p->pos] == ']') { p->pos++; return j; }
    for (;;) {
      if (j->u.arr.len == j->u.arr.cap) {
        j->u.arr.cap = j->u.arr.cap ? j->u.arr.cap * 2 : 4;
        j->u.arr.items = (Json **)realloc(j->u.arr.items, j->u.arr.cap * sizeof(Json *));
      }
      j->u.arr.items[j->u.arr.len++] = parse_value(p);
      skip_ws(p);
      if (p->src[p->pos] == ',') p->pos++;
      else { p->pos++; break; }
    }
    return j;
  }
  if (c == '{') {
    j->kind = J_OBJ;
    p->pos++;
    skip_ws(p);
    if (p->pos < p->len && p->src[p->pos] == '}') { p->pos++; return j; }
    for (;;) {
      skip_ws(p);
      size_t klen = 0;
      char *k = parse_str(p, &klen);
      skip_ws(p);
      p->pos++; // ':'
      Json *v = parse_value(p);
      // preserve insertion order (update existing or append)
      int found = 0;
      for (size_t idx = 0; idx < j->u.obj.len; idx++) {
        if (j->u.obj.entries[idx].klen == klen && memcmp(j->u.obj.entries[idx].k, k, klen) == 0) {
          free(k);
          json_free(j->u.obj.entries[idx].v);
          j->u.obj.entries[idx].v = v;
          found = 1;
          break;
        }
      }
      if (!found) {
        if (j->u.obj.len == j->u.obj.cap) {
          j->u.obj.cap = j->u.obj.cap ? j->u.obj.cap * 2 : 4;
          j->u.obj.entries = (JEntry *)realloc(j->u.obj.entries, j->u.obj.cap * sizeof(JEntry));
        }
        j->u.obj.entries[j->u.obj.len++] = (JEntry){k, klen, v};
      }
      skip_ws(p);
      if (p->src[p->pos] == ',') p->pos++;
      else { p->pos++; break; }
    }
    return j;
  }
  if (c == 't') { p->pos += 4; j->kind = J_BOOL; j->u.b = 1; return j; }
  if (c == 'f') { p->pos += 5; j->kind = J_BOOL; j->u.b = 0; return j; }
  if (c == 'n') { p->pos += 4; j->kind = J_NULL; return j; }
  j->kind = J_INT;
  j->u.i = parse_int_val(p);
  return j;
}

static Json *transform(const Json *j, int64_t depth) {
  Json *out = (Json *)calloc(1, sizeof(Json));
  out->kind = j->kind;
  switch (j->kind) {
    case J_NULL: break;
    case J_BOOL: out->u.b = !j->u.b; break;
    case J_INT: out->u.i = (int64_t)((uint64_t)j->u.i * 3ULL + (uint64_t)depth); break;
    case J_STR:
      out->u.str.len = j->u.str.len;
      out->u.str.s = (char *)malloc(j->u.str.len + 1);
      memcpy(out->u.str.s, j->u.str.s, j->u.str.len + 1);
      break;
    case J_ARR:
      out->u.arr.len = j->u.arr.len;
      out->u.arr.cap = j->u.arr.len;
      if (j->u.arr.len) {
        out->u.arr.items = (Json **)malloc(j->u.arr.len * sizeof(Json *));
        for (size_t i = 0; i < j->u.arr.len; i++) out->u.arr.items[i] = transform(j->u.arr.items[i], depth + 1);
      }
      break;
    case J_OBJ:
      out->u.obj.len = j->u.obj.len;
      out->u.obj.cap = j->u.obj.len;
      if (j->u.obj.len) {
        out->u.obj.entries = (JEntry *)malloc(j->u.obj.len * sizeof(JEntry));
        for (size_t i = 0; i < j->u.obj.len; i++) {
          size_t kl = j->u.obj.entries[i].klen;
          char *kc = (char *)malloc(kl + 1);
          memcpy(kc, j->u.obj.entries[i].k, kl + 1);
          out->u.obj.entries[i] = (JEntry){kc, kl, transform(j->u.obj.entries[i].v, depth + 1)};
        }
      }
      break;
  }
  return out;
}

static void write_escaped(Buf *out, const char *s, size_t len) {
  buf_push(out, '"');
  for (size_t i = 0; i < len; i++) {
    uint8_t c = (uint8_t)s[i];
    if (c == '"') buf_push_mem(out, "\\\"", 2);
    else if (c == '\\') buf_push_mem(out, "\\\\", 2);
    else if (c == '\n') buf_push_mem(out, "\\n", 2);
    else buf_push(out, c);
  }
  buf_push(out, '"');
}

static void write_json(Buf *out, const Json *j) {
  switch (j->kind) {
    case J_NULL: buf_push_mem(out, "null", 4); break;
    case J_BOOL: buf_push_str(out, j->u.b ? "true" : "false"); break;
    case J_INT: {
      char tmp[32];
      int n = snprintf(tmp, sizeof(tmp), "%lld", (long long)j->u.i);
      buf_push_mem(out, tmp, (size_t)n);
      break;
    }
    case J_STR: write_escaped(out, j->u.str.s, j->u.str.len); break;
    case J_ARR:
      buf_push(out, '[');
      for (size_t i = 0; i < j->u.arr.len; i++) {
        if (i) buf_push(out, ',');
        write_json(out, j->u.arr.items[i]);
      }
      buf_push(out, ']');
      break;
    case J_OBJ:
      buf_push(out, '{');
      for (size_t i = 0; i < j->u.obj.len; i++) {
        if (i) buf_push(out, ',');
        write_escaped(out, j->u.obj.entries[i].k, j->u.obj.entries[i].klen);
        buf_push(out, ':');
        write_json(out, j->u.obj.entries[i].v);
      }
      buf_push(out, '}');
      break;
  }
}

static uint64_t count_utf8_runes(const char *s, size_t len) {
  uint64_t cnt = 0;
  for (size_t i = 0; i < len; i++) {
    if (((uint8_t)s[i] & 0xC0u) != 0x80u) cnt++;
  }
  return cnt;
}

// Simple open-addressed string set for unique tag counting
typedef struct {
  const char **keys;
  size_t *lens;
  size_t cap;
  size_t count;
} StrSet;

static uint64_t fnv1a(const uint8_t *p, size_t n) {
  uint64_t h = 0xcbf29ce484222325ULL;
  for (size_t i = 0; i < n; i++) h = (h ^ p[i]) * 1099511628211ULL;
  return h;
}

static void strset_init(StrSet *s, size_t cap) {
  s->keys = (const char **)calloc(cap, sizeof(const char *));
  s->lens = (size_t *)calloc(cap, sizeof(size_t));
  s->cap = cap;
  s->count = 0;
}

static void strset_insert(StrSet *s, const char *k, size_t len) {
  if (s->count * 2 >= s->cap) {
    StrSet ns;
    strset_init(&ns, s->cap * 2);
    for (size_t i = 0; i < s->cap; i++) {
      if (s->keys[i]) strset_insert(&ns, s->keys[i], s->lens[i]);
    }
    free(s->keys);
    free(s->lens);
    *s = ns;
  }
  uint64_t h = fnv1a((const uint8_t *)k, len);
  size_t mask = s->cap - 1;
  size_t idx = (size_t)h & mask;
  while (s->keys[idx]) {
    if (s->lens[idx] == len && memcmp(s->keys[idx], k, len) == 0) return;
    idx = (idx + 1) & mask;
  }
  s->keys[idx] = k;
  s->lens[idx] = len;
  s->count++;
}

static uint64_t count_runes_and_tags(const Json *j, StrSet *tags) {
  switch (j->kind) {
    case J_NULL: return 1;
    case J_BOOL: return j->u.b ? 2 : 3;
    case J_INT: return (uint64_t)(j->u.i & 255);
    case J_STR:
      strset_insert(tags, j->u.str.s, j->u.str.len);
      return count_utf8_runes(j->u.str.s, j->u.str.len);
    case J_ARR: {
      uint64_t sum = 0;
      for (size_t i = 0; i < j->u.arr.len; i++) sum += count_runes_and_tags(j->u.arr.items[i], tags);
      return sum;
    }
    case J_OBJ: {
      uint64_t sum = 0;
      for (size_t i = 0; i < j->u.obj.len; i++) {
        sum += count_utf8_runes(j->u.obj.entries[i].k, j->u.obj.entries[i].klen);
        sum += count_runes_and_tags(j->u.obj.entries[i].v, tags);
      }
      return sum;
    }
  }
  return 0;
}

typedef struct Thunk Thunk;
typedef struct { int done; uint64_t val; Thunk *next; } Bounce;
struct Thunk { Bounce (*call)(Thunk *); int which; int n; uint64_t acc; };
static Bounce mutual_step(Thunk *t) {
  if (t->n == 0) return (Bounce){1, t->acc, NULL};
  Thunk *next = (Thunk *)malloc(sizeof(*next));
  next->which = t->which ^ 1; next->n = t->n - 1;
  next->acc = t->which ? (t->acc ^ ((uint64_t)t->n * 13ULL)) : (t->acc + (uint64_t)t->n * 7ULL);
  next->call = mutual_step;
  return (Bounce){0, 0, next};
}
static uint64_t trampoline(int n, uint64_t acc) {
  Thunk *t = (Thunk *)malloc(sizeof(*t));
  t->call = mutual_step; t->which = 0; t->n = n; t->acc = acc;
  for (;;) { Bounce b = t->call(t); free(t); if (b.done) return b.val; t = b.next; }
}

static Buf build_fixture(int n_items) {
  Buf out = {NULL, 0, 0};
  buf_push_str(&out, "{\"records\":[");
  for (int i = 0; i < n_items; i++) {
    if (i > 0) buf_push(&out, ',');
    char tag[64];
    int m = i % 4;
    if (m == 0) snprintf(tag, sizeof(tag), "alpha_\xe9\x9b\xaa_%d", i % 16);
    else if (m == 1) snprintf(tag, sizeof(tag), "beta_\xf0\x9f\x9a\x80_%d", i % 16);
    else if (m == 2) snprintf(tag, sizeof(tag), "gamma_\xce\xb1\xce\xb2_%d", i % 16);
    else snprintf(tag, sizeof(tag), "delta\\nquote\\\"_%d", i % 16);
    char rec[256];
    int n = snprintf(rec, sizeof(rec),
      "{\"id\":%d,\"name\":\"%s\",\"active\":%s,\"meta\":{\"score\":%d,\"nil\":null,\"nums\":[%d,%d,%d]}}",
      i, tag, (i % 2 == 0) ? "true" : "false", i * 17 - 500, i, i + 1, i * 2);
    buf_push_mem(&out, rec, (size_t)n);
  }
  buf_push_str(&out, "]}");
  return out;
}

static uint64_t run_once(const Buf *src, int reps, int tramp_steps) {
  uint64_t acc = 0;
  for (int i = 0; i < reps; i++) {
    Parser p = {src->data, src->len, 0};
    Json *ast = parse_value(&p);
    Json *ast2 = transform(ast, 1);
    StrSet tags;
    strset_init(&tags, 128);
    uint64_t rcount = count_runes_and_tags(ast2, &tags);
    Buf ser = {NULL, 0, 0};
    write_json(&ser, ast2);
    uint64_t h = fnv1a(ser.data, ser.len);
    acc = acc * 31ULL + h + rcount + (uint64_t)tags.count;
    free(ser.data);
    free(tags.keys);
    free(tags.lens);
    json_free(ast2);
    json_free(ast);
  }
  return acc ^ trampoline(tramp_steps, 17);
}

int main(int argc, char **argv) {
  int warmup = (argc > 1) ? atoi(argv[1]) : 1;
  int runs = (argc > 2) ? atoi(argv[2]) : 3;
  int reps = (argc > 3) ? atoi(argv[3]) : 10;
  Buf src = build_fixture(250);
  int tramp_steps = 10000;
  uint64_t last = 0;
  for (int w = 0; w < warmup; w++) last = run_once(&src, reps, tramp_steps);
  for (int r = 0; r < runs; r++) {
    uint64_t t0 = monotonic_ns();
    last = run_once(&src, reps, tramp_steps);
    uint64_t dt = monotonic_ns() - t0;
    printf("RUN_MS=%.6f\n", (double)dt / 1000000.0);
  }
  printf("CHECKSUM=%016llx\n", (unsigned long long)last);
  free(src.data);
  return 0;
}
