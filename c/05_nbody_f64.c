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

static const double SOLAR_MASS = 39.47841760435743;
static const double DAYS_PER_YEAR = 365.24;

typedef struct {
  double x, y, z, vx, vy, vz, mass;
} Body;

static inline double sqrt_nr(double x) {
  double g = (x > 1.0) ? (x * 0.5) : 1.0;
  for (int i = 0; i < 12; i++) g = 0.5 * (g + x / g);
  return g;
}

static inline uint64_t f64_bits(double v) {
  uint64_t b;
  memcpy(&b, &v, 8);
  return b;
}

static void init_bodies(Body b[5]) {
  b[0] = (Body){0.0, 0.0, 0.0, 0.0, 0.0, 0.0, SOLAR_MASS};
  b[1] = (Body){
    4.84143144246472090e+00, -1.16032004402742839e+00, -1.03622044471123109e-01,
    1.66007664274403694e-03 * DAYS_PER_YEAR, 7.69901118419740425e-03 * DAYS_PER_YEAR, -6.90460016972063023e-05 * DAYS_PER_YEAR,
    9.54791938424326609e-04 * SOLAR_MASS
  };
  b[2] = (Body){
    8.34336671824457987e+00, 4.12479856412430479e+00, -4.03523417114321381e-01,
    -2.76742510726862411e-03 * DAYS_PER_YEAR, 4.99852801234917238e-03 * DAYS_PER_YEAR, 2.30417297573763929e-05 * DAYS_PER_YEAR,
    2.85885980666130812e-04 * SOLAR_MASS
  };
  b[3] = (Body){
    1.28943695621391310e+01, -1.51111514016986312e+01, -2.23307578892655734e-01,
    2.96460137564761618e-03 * DAYS_PER_YEAR, 2.37847173959480950e-03 * DAYS_PER_YEAR, -2.96589568540237556e-05 * DAYS_PER_YEAR,
    4.36624404335156298e-05 * SOLAR_MASS
  };
  b[4] = (Body){
    1.53796971148509165e+01, -2.59193146099879641e+01, 1.79258772950371181e-01,
    2.68067772490389322e-03 * DAYS_PER_YEAR, 1.62824170038242295e-03 * DAYS_PER_YEAR, -9.51592254519715870e-05 * DAYS_PER_YEAR,
    5.15138902046611451e-05 * SOLAR_MASS
  };
  double px = 0.0, py = 0.0, pz = 0.0;
  for (int i = 0; i < 5; i++) {
    px += b[i].vx * b[i].mass;
    py += b[i].vy * b[i].mass;
    pz += b[i].vz * b[i].mass;
  }
  b[0].vx = -px / SOLAR_MASS;
  b[0].vy = -py / SOLAR_MASS;
  b[0].vz = -pz / SOLAR_MASS;
}

static double energy(const Body b[5]) {
  double e = 0.0;
  for (int i = 0; i < 5; i++) {
    e += 0.5 * b[i].mass * (b[i].vx * b[i].vx + b[i].vy * b[i].vy + b[i].vz * b[i].vz);
    for (int j = i + 1; j < 5; j++) {
      double dx = b[i].x - b[j].x;
      double dy = b[i].y - b[j].y;
      double dz = b[i].z - b[j].z;
      double dist = sqrt_nr(dx * dx + dy * dy + dz * dz);
      e -= (b[i].mass * b[j].mass) / dist;
    }
  }
  return e;
}

static void advance(Body b[5], double dt) {
  for (int i = 0; i < 5; i++) {
    for (int j = i + 1; j < 5; j++) {
      double dx = b[i].x - b[j].x;
      double dy = b[i].y - b[j].y;
      double dz = b[i].z - b[j].z;
      double dsq = dx * dx + dy * dy + dz * dz;
      double dist = sqrt_nr(dsq);
      double mag = dt / (dsq * dist);
      double mj = b[j].mass * mag;
      double mi = b[i].mass * mag;
      b[i].vx -= dx * mj; b[i].vy -= dy * mj; b[i].vz -= dz * mj;
      b[j].vx += dx * mi; b[j].vy += dy * mi; b[j].vz += dz * mi;
    }
  }
  for (int k = 0; k < 5; k++) {
    b[k].x += dt * b[k].vx;
    b[k].y += dt * b[k].vy;
    b[k].z += dt * b[k].vz;
  }
}

static uint64_t run_once(int steps) {
  Body b[5];
  init_bodies(b);
  double e0 = energy(b);
  for (int s = 0; s < steps; s++) advance(b, 0.01);
  double e1 = energy(b);
  return f64_bits(e0) ^ f64_bits(e1) ^ f64_bits(b[1].x);
}

int main(int argc, char **argv) {
  int warmup = argc > 1 ? atoi(argv[1]) : 1;
  int reps = argc > 2 ? atoi(argv[2]) : 5;
  int steps = argc > 3 ? atoi(argv[3]) : 100000;
  uint64_t last = 0;
  for (int w = 0; w < warmup; w++) last = run_once(steps);
  for (int r = 0; r < reps; r++) {
    uint64_t t0 = monotonic_ns();
    last = run_once(steps);
    uint64_t t1 = monotonic_ns();
    printf("RUN_MS=%.6f\n", (double)(t1 - t0) / 1e6);
  }
  printf("CHECKSUM=%016llx\n", (unsigned long long)last);
  return 0;
}
