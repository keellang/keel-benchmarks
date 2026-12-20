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

static const uint64_t IV[8] = {
  0x6a09e667f3bcc908ULL, 0xbb67ae8584caa73bULL,
  0x3c6ef372fe94f82bULL, 0xa54ff53a5f1d36f1ULL,
  0x510e527fade682d1ULL, 0x9b05688c2b3e6c1fULL,
  0x1f83d9abfb41bd6bULL, 0x5be0cd19137e2179ULL
};

static const uint8_t SIGMA[10][16] = {
  { 0, 1, 2, 3, 4, 5, 6, 7, 8, 9,10,11,12,13,14,15},
  {14,10, 4, 8, 9,15,13, 6, 1,12, 0, 2,11, 7, 5, 3},
  {11, 8,12, 0, 5, 2,15,13,10,14, 3, 6, 7, 1, 9, 4},
  { 7, 9, 3, 1,13,12,11,14, 2, 6, 5,10, 4, 0,15, 8},
  { 9, 0, 5, 7, 2, 4,10,15,14, 1,11,12, 6, 8, 3,13},
  { 2,12, 6,10, 0,11, 8, 3, 4,13, 7, 5,15,14, 1, 9},
  {12, 5, 1,15,14,13, 4,10, 0, 7, 6, 3, 9, 2, 8,11},
  {13,11, 7,14,12, 1, 3, 9, 5, 0,15, 4, 8, 6, 2,10},
  { 6,15,14, 9,11, 3, 0, 8,12, 2,13, 7, 1, 4,10, 5},
  {10, 2, 8, 4, 7, 6, 1, 5,15,11, 9,14, 3,12,13, 0}
};

static inline uint64_t rotr64(uint64_t x, unsigned n) {
  return (x >> n) | (x << (64u - n));
}

static inline uint64_t load_le64(const uint8_t *p) {
  uint64_t v;
  memcpy(&v, p, 8);
  return v;
}

#define G(r, i, a, b, c, d) do { \
  a = a + b + m[s[2*(i)+0]]; d = rotr64(d ^ a, 32); \
  c = c + d;                 b = rotr64(b ^ c, 24); \
  a = a + b + m[s[2*(i)+1]]; d = rotr64(d ^ a, 16); \
  c = c + d;                 b = rotr64(b ^ c, 63); \
} while (0)

static uint64_t blake2b_256_xor_first(const uint8_t *data, size_t total, uint64_t salt) {
  uint64_t h[8];
  memcpy(h, IV, sizeof(h));
  h[0] ^= 0x01010020ULL;
  size_t offset = 0;
  for (;;) {
    int last = (total - offset) <= 128;
    size_t end_pos = last ? total : offset + 128;
    uint64_t flag = last ? ~0ULL : 0ULL;
    uint64_t m[16];
    if (end_pos - offset == 128) {
      for (int i = 0; i < 16; i++) m[i] = load_le64(data + offset + (size_t)i * 8);
    } else {
      uint8_t blk[128];
      memset(blk, 0, 128);
      memcpy(blk, data + offset, end_pos - offset);
      for (int i = 0; i < 16; i++) m[i] = load_le64(blk + (size_t)i * 8);
    }
    if (offset == 0) m[0] ^= (salt & 255ULL);

    uint64_t v[16];
    memcpy(v, h, 8 * sizeof(uint64_t));
    memcpy(v + 8, IV, 8 * sizeof(uint64_t));
    v[12] ^= (uint64_t)end_pos;
    v[14] ^= flag;

    for (int r = 0; r < 12; r++) {
      const uint8_t *s = SIGMA[r % 10];
      G(r, 0, v[0], v[4], v[8],  v[12]);
      G(r, 1, v[1], v[5], v[9],  v[13]);
      G(r, 2, v[2], v[6], v[10], v[14]);
      G(r, 3, v[3], v[7], v[11], v[15]);
      G(r, 4, v[0], v[5], v[10], v[15]);
      G(r, 5, v[1], v[6], v[11], v[12]);
      G(r, 6, v[2], v[7], v[8],  v[13]);
      G(r, 7, v[3], v[4], v[9],  v[14]);
    }
    for (int i = 0; i < 8; i++) h[i] ^= v[i] ^ v[i + 8];
    if (last) break;
    offset += 128;
  }
  return h[0] ^ h[1] ^ h[2] ^ h[3];
}

static uint8_t *make_buffer(size_t size) {
  uint8_t *buf = (uint8_t *)malloc(size);
  uint64_t state = 0x123456789abcdef0ULL;
  for (size_t i = 0; i < size; i += 8) {
    state += 0x9e3779b97f4a7c15ULL;
    uint64_t z = state;
    z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
    z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
    z = z ^ (z >> 31);
    memcpy(buf + i, &z, 8);
  }
  return buf;
}

static uint64_t scalar_kernel(int rounds) {
  uint64_t acc = 0x8000000000000000ULL;
  double f = -0.0;
  for (int i = 0; i < rounds; i++) {
    unsigned sh = (unsigned)(i & 63);
    acc = acc * 6364136223846793005ULL + 1442695040888963407ULL;
    acc = acc ^ (acc >> sh) ^ (acc << (63u - sh));
    double x = (double)((i & 1023) - 512) * 0.0009765625;
    f = f * 0.5 + (x * x - 0.125) * 0.25;
  }
  uint64_t fi = (f > 0.0) ? 1ULL : ((f < 0.0) ? 2ULL : 3ULL);
  return acc ^ fi;
}

static uint64_t run_once(const uint8_t *buf, size_t size, int hash_reps, int scalar_reps) {
  uint64_t acc = 0;
  for (int i = 0; i < hash_reps; i++) {
    acc ^= blake2b_256_xor_first(buf, size, (uint64_t)i);
  }
  return acc ^ scalar_kernel(scalar_reps);
}

int main(int argc, char **argv) {
  int warmup = (argc > 1) ? atoi(argv[1]) : 1;
  int runs = (argc > 2) ? atoi(argv[2]) : 3;
  int hash_reps = (argc > 3) ? atoi(argv[3]) : 4;
  size_t size = 1048576;
  uint8_t *buf = make_buffer(size);
  int scalar_reps = 1000000;
  uint64_t last = 0;
  for (int w = 0; w < warmup; w++) last = run_once(buf, size, hash_reps, scalar_reps);
  for (int r = 0; r < runs; r++) {
    uint64_t t0 = monotonic_ns();
    last = run_once(buf, size, hash_reps, scalar_reps);
    uint64_t dt = monotonic_ns() - t0;
    printf("RUN_MS=%.6f\n", (double)dt / 1000000.0);
  }
  printf("CHECKSUM=%016llx\n", (unsigned long long)last);
  free(buf);
  return 0;
}
