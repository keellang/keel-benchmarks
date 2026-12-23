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

typedef struct Tree {
  struct Tree *left;
  struct Tree *right;
  int64_t val; // leaf value or node tag
} Tree;

// Idiomatic C best practice: bump arena for scoped trees + malloc/free for mutated holders
typedef struct ArenaChunk {
  struct ArenaChunk *next;
  size_t used;
  size_t cap;
  Tree data[];
} ArenaChunk;

typedef struct Arena {
  ArenaChunk *head;
} Arena;

static Tree *arena_alloc(Arena *a) {
  if (!a->head || a->head->used == a->head->cap) {
    size_t cap = a->head ? a->head->cap * 2 : 4096;
    if (cap > 65536) cap = 65536;
    ArenaChunk *c = (ArenaChunk *)malloc(sizeof(ArenaChunk) + cap * sizeof(Tree));
    c->next = a->head;
    c->used = 0;
    c->cap = cap;
    a->head = c;
  }
  return &a->head->data[a->head->used++];
}

static void arena_free(Arena *a) {
  ArenaChunk *c = a->head;
  while (c) {
    ArenaChunk *n = c->next;
    free(c);
    c = n;
  }
  a->head = NULL;
}

static Tree *make_tree_arena(Arena *a, int depth, uint64_t seed) {
  Tree *t = arena_alloc(a);
  if (depth <= 0) {
    t->left = NULL;
    t->right = NULL;
    t->val = (int64_t)seed;
  } else {
    t->left = make_tree_arena(a, depth - 1, seed * 3ULL + 1ULL);
    t->right = make_tree_arena(a, depth - 1, seed * 5ULL + 2ULL);
    t->val = (int64_t)((seed ^ (uint64_t)depth) & 0xFFFFULL);
  }
  return t;
}

static Tree *make_tree_heap(int depth, uint64_t seed) {
  Tree *t = (Tree *)malloc(sizeof(Tree));
  if (depth <= 0) {
    t->left = NULL;
    t->right = NULL;
    t->val = (int64_t)seed;
  } else {
    t->left = make_tree_heap(depth - 1, seed * 3ULL + 1ULL);
    t->right = make_tree_heap(depth - 1, seed * 5ULL + 2ULL);
    t->val = (int64_t)((seed ^ (uint64_t)depth) & 0xFFFFULL);
  }
  return t;
}

static void free_tree_heap(Tree *t) {
  if (!t) return;
  free_tree_heap(t->left);
  free_tree_heap(t->right);
  free(t);
}

static uint64_t check_tree(const Tree *t) {
  if (!t->left) return (uint64_t)t->val;
  return check_tree(t->left) - check_tree(t->right) + (uint64_t)t->val;
}

typedef struct Holder {
  Tree *tree;
  char *label;
  int64_t rev;
} Holder;

static volatile uint64_t g_sink;

static uint64_t run_once(int max_depth, int barrier_rounds) {
#ifdef USE_ARENA
  Arena stretch_arena = {NULL};
  Tree *stretch = make_tree_arena(&stretch_arena, max_depth + 1, 7);
  uint64_t acc = check_tree(stretch);
  arena_free(&stretch_arena);
#else
  Tree *stretch = make_tree_heap(max_depth + 1, 7);
  uint64_t acc = check_tree(stretch);
  free_tree_heap(stretch);
#endif

#ifdef USE_ARENA
  Arena long_arena = {NULL};
  Tree *long_lived = make_tree_arena(&long_arena, max_depth, 13);
#else
  Tree *long_lived = make_tree_heap(max_depth, 13);
#endif

  for (int depth = 4; depth <= max_depth; depth += 2) {
    int iters = 1 << (max_depth - depth + 4);
    uint64_t chk = 0;
    for (int i = 0; i < iters; i++) {
 #ifdef USE_ARENA
      Arena a = {NULL};
      Tree *t = make_tree_arena(&a, depth, (uint64_t)i);
 #else
      Tree *t = make_tree_heap(depth, (uint64_t)i);
 #endif
      chk += check_tree(t);
 #ifndef USE_ARENA
      free_tree_heap(t);
 #endif
 #ifdef USE_ARENA
      arena_free(&a);
 #endif
    }
    acc = acc * 31ULL + chk;
  }

  const int num_holders = 2048;
  Holder *holders = (Holder *)malloc((size_t)num_holders * sizeof(Holder));
  for (int i = 0; i < num_holders; i++) {
    holders[i].tree = make_tree_heap(3, (uint64_t)i);
    char buf[32];
    int n = snprintf(buf, sizeof(buf), "h_%d", i);
    holders[i].label = (char *)malloc((size_t)n + 1);
    memcpy(holders[i].label, buf, (size_t)n + 1);
    holders[i].rev = 0;
  }

  for (int p = 0; p < 16; p++) {
 #ifdef USE_ARENA
    Arena a = {NULL};
    uint64_t burst = check_tree(make_tree_arena(&a, 11, (uint64_t)p));
    arena_free(&a);
 #else
    Tree *burst_tree = make_tree_heap(11, (uint64_t)p);
    uint64_t burst = check_tree(burst_tree);
    free_tree_heap(burst_tree);
 #endif
    g_sink ^= burst;
  }

  for (int r = 0; r < barrier_rounds; r++) {
    for (int k = 0; k < 128; k++) {
      int idx = (r * 37 + k * 17) & (num_holders - 1);
      free_tree_heap(holders[idx].tree);
      free(holders[idx].label);
      holders[idx].tree = make_tree_heap(4, (uint64_t)(r * 1000 + k));
      char buf[32];
      int n = snprintf(buf, sizeof(buf), "r%d_k%d", r, k);
      holders[idx].label = (char *)malloc((size_t)n + 1);
      memcpy(holders[idx].label, buf, (size_t)n + 1);
      holders[idx].rev += 1;
    }
  }

  uint64_t h_acc = check_tree(long_lived);
  for (int i = 0; i < num_holders; i++) {
    h_acc = h_acc * 33ULL + check_tree(holders[i].tree) + (uint64_t)strlen(holders[i].label) + (uint64_t)holders[i].rev;
    free_tree_heap(holders[i].tree);
    free(holders[i].label);
  }
  free(holders);
#ifdef USE_ARENA
  arena_free(&long_arena);
#else
  free_tree_heap(long_lived);
#endif
  return acc ^ h_acc;
}

int main(int argc, char **argv) {
  int warmup = (argc > 1) ? atoi(argv[1]) : 1;
  int runs = (argc > 2) ? atoi(argv[2]) : 3;
  int max_depth = (argc > 3) ? atoi(argv[3]) : 14;
  int barrier_rounds = (argc > 4) ? atoi(argv[4]) : 120;
  uint64_t last = 0;
  for (int w = 0; w < warmup; w++) last = run_once(max_depth, barrier_rounds);
  for (int r = 0; r < runs; r++) {
    uint64_t t0 = monotonic_ns();
    last = run_once(max_depth, barrier_rounds);
    uint64_t dt = monotonic_ns() - t0;
    printf("RUN_MS=%.6f\n", (double)dt / 1000000.0);
  }
  printf("CHECKSUM=%016llx\n", (unsigned long long)last);
  return 0;
}
