#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <direct.h>
#include <windows.h>
#include <winsock2.h>
#include <ws2tcpip.h>
typedef SOCKET sock_t;
#define CLOSESOCK closesocket
#define THREAD_RET DWORD WINAPI
typedef HANDLE thread_t;
static thread_t thread_start(LPTHREAD_START_ROUTINE fn, void *arg) {
  return CreateThread(NULL, 0, fn, arg, 0, NULL);
}
static void thread_join(thread_t t) {
  WaitForSingleObject(t, INFINITE);
  CloseHandle(t);
}
static unsigned long host_pid(void) { return (unsigned long)GetCurrentProcessId(); }
static int make_dir(const char *p) { return _mkdir(p); }
static int remove_dir(const char *p) { return _rmdir(p); }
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
#include <arpa/inet.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <pthread.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <unistd.h>
typedef int sock_t;
#define INVALID_SOCKET (-1)
#define CLOSESOCK close
#define THREAD_RET void *
typedef pthread_t thread_t;
static thread_t thread_start(void *(*fn)(void *), void *arg) {
  pthread_t t;
  pthread_create(&t, NULL, fn, arg);
  return t;
}
static void thread_join(thread_t t) { pthread_join(t, NULL); }
static unsigned long host_pid(void) { return (unsigned long)getpid(); }
static int make_dir(const char *p) { return mkdir(p, 0755); }
static int remove_dir(const char *p) { return rmdir(p); }
static uint64_t monotonic_ns(void) {
  struct timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
}
#endif

static uint64_t splitmix64(uint64_t x) {
  uint64_t z = x + 0x9e3779b97f4a7c15ULL;
  z = (z ^ (z >> 30)) * 0xbf58476d1ce4e5b9ULL;
  z = (z ^ (z >> 27)) * 0x94d049bb133111ebULL;
  return z ^ (z >> 31);
}

static void set_nodelay(sock_t s) {
  int one = 1;
  setsockopt(s, IPPROTO_TCP, TCP_NODELAY, (const char *)&one, sizeof(one));
}

static int io_all(sock_t s, uint8_t *buf, int n, int is_write) {
  int off = 0;
  while (off < n) {
    int k = is_write ? (int)send(s, (const char *)(buf + off), n - off, 0)
                     : (int)recv(s, (char *)(buf + off), n - off, 0);
    if (k <= 0) return 0;
    off += k;
  }
  return 1;
}

typedef struct {
  sock_t s;
  int reqs;
} server_conn_arg_t;

static THREAD_RET server_conn_fn(void *vp) {
  server_conn_arg_t *a = (server_conn_arg_t *)vp;
  uint8_t buf[128];
  set_nodelay(a->s);
  for (int r = 0; r < a->reqs; r++) {
    if (!io_all(a->s, buf, 128, 0)) break;
    for (int w = 0; w < 16; w++) {
      uint64_t v;
      memcpy(&v, buf + w * 8, 8);
      v ^= 0x5a5a5a5a5a5a5a5aULL;
      memcpy(buf + w * 8, &v, 8);
    }
    if (!io_all(a->s, buf, 128, 1)) break;
  }
  CLOSESOCK(a->s);
  free(a);
  return 0;
}

typedef struct {
  sock_t listener;
  int conns;
  int reqs;
} accept_arg_t;

static THREAD_RET accept_loop_fn(void *vp) {
  accept_arg_t *a = (accept_arg_t *)vp;
  thread_t *workers = (thread_t *)calloc((size_t)a->conns, sizeof(thread_t));
  int spawned = 0;
  for (int i = 0; i < a->conns; i++) {
    sock_t s = accept(a->listener, NULL, NULL);
    if (s == INVALID_SOCKET) continue;
    server_conn_arg_t *ca = (server_conn_arg_t *)malloc(sizeof(*ca));
    ca->s = s;
    ca->reqs = a->reqs;
    workers[spawned++] = thread_start(server_conn_fn, ca);
  }
  for (int i = 0; i < spawned; i++) thread_join(workers[i]);
  free(workers);
  return 0;
}

typedef struct {
  int cid;
  int reqs;
  int port;
  uint64_t out_xor;
} client_arg_t;

static THREAD_RET client_fn(void *vp) {
  client_arg_t *a = (client_arg_t *)vp;
  sock_t s = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
  struct sockaddr_in addr;
  memset(&addr, 0, sizeof(addr));
  addr.sin_family = AF_INET;
  addr.sin_port = htons((uint16_t)a->port);
  inet_pton(AF_INET, "127.0.0.1", &addr.sin_addr);
  if (connect(s, (struct sockaddr *)&addr, sizeof(addr)) != 0) {
    CLOSESOCK(s);
    return 0;
  }
  set_nodelay(s);
  uint8_t buf[128];
  uint64_t acc = 0;
  for (int r = 0; r < a->reqs; r++) {
    for (int w = 0; w < 16; w++) {
      uint64_t v = splitmix64(((uint64_t)a->cid << 20) ^ ((uint64_t)r << 4) ^ (uint64_t)w);
      memcpy(buf + w * 8, &v, 8);
    }
    if (!io_all(s, buf, 128, 1)) break;
    if (!io_all(s, buf, 128, 0)) break;
    for (int w = 0; w < 16; w++) {
      uint64_t v;
      memcpy(&v, buf + w * 8, 8);
      acc ^= v;
    }
  }
  CLOSESOCK(s);
  a->out_xor = acc;
  return 0;
}

static uint64_t run_once(int conns, int reqs, int num_files) {
  sock_t listener = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
  int one = 1;
  setsockopt(listener, SOL_SOCKET, SO_REUSEADDR, (const char *)&one, sizeof(one));
  struct sockaddr_in addr;
  memset(&addr, 0, sizeof(addr));
  addr.sin_family = AF_INET;
  addr.sin_port = 0;
  inet_pton(AF_INET, "127.0.0.1", &addr.sin_addr);
  bind(listener, (struct sockaddr *)&addr, sizeof(addr));
  listen(listener, conns > 64 ? conns : 64);
  socklen_t alen = sizeof(addr);
  getsockname(listener, (struct sockaddr *)&addr, &alen);
  int port = (int)ntohs(addr.sin_port);

  accept_arg_t aa = {listener, conns, reqs};
  thread_t at = thread_start(accept_loop_fn, &aa);

  client_arg_t *cs = (client_arg_t *)calloc((size_t)conns, sizeof(*cs));
  thread_t *ts = (thread_t *)calloc((size_t)conns, sizeof(*ts));
  for (int i = 0; i < conns; i++) {
    cs[i].cid = i;
    cs[i].reqs = reqs;
    cs[i].port = port;
    ts[i] = thread_start(client_fn, &cs[i]);
  }
  uint64_t net_xor = 0;
  for (int i = 0; i < conns; i++) {
    thread_join(ts[i]);
    net_xor ^= cs[i].out_xor;
  }
  thread_join(at);
  CLOSESOCK(listener);
  free(ts);
  free(cs);

  char dir[128];
  snprintf(dir, sizeof(dir), "keel_bench10_%lu", host_pid());
  make_dir(dir);
  uint64_t fs_xor = 0;
  uint64_t page[512];
  for (int f = 0; f < num_files; f++) {
    char path[192];
    snprintf(path, sizeof(path), "%s/f_%d.bin", dir, f);
    for (int w = 0; w < 512; w++) {
      page[w] = splitmix64(((uint64_t)f << 16) ^ (uint64_t)w ^ 0x1234ULL);
    }
    FILE *fp = fopen(path, "wb");
    if (fp) {
      fwrite(page, sizeof(uint64_t), 512, fp);
      fclose(fp);
    }
  }
  for (int f = 0; f < num_files; f++) {
    char path[192];
    snprintf(path, sizeof(path), "%s/f_%d.bin", dir, f);
    FILE *fp = fopen(path, "rb");
    if (fp) {
      size_t got = fread(page, sizeof(uint64_t), 512, fp);
      fclose(fp);
      for (size_t w = 0; w < got; w++) fs_xor ^= splitmix64(page[w]);
    }
    remove(path);
  }
  remove_dir(dir);

  return net_xor ^ fs_xor ^
         splitmix64((uint64_t)conns * 1000003ULL + (uint64_t)reqs * 1009ULL + (uint64_t)num_files);
}

int main(int argc, char **argv) {
#ifdef _WIN32
  WSADATA wsa;
  WSAStartup(MAKEWORD(2, 2), &wsa);
#endif
  int warmup = argc > 1 ? atoi(argv[1]) : 1;
  int runs = argc > 2 ? atoi(argv[2]) : 3;
  int conns = argc > 3 ? atoi(argv[3]) : 4;
  int reqs = argc > 4 ? atoi(argv[4]) : 16;
  int files = argc > 5 ? atoi(argv[5]) : 16;
  uint64_t last = 0;
  for (int w = 0; w < warmup; w++) last = run_once(conns, reqs, files);
  for (int r = 0; r < runs; r++) {
    uint64_t t0 = monotonic_ns();
    last = run_once(conns, reqs, files);
    double ms = (double)(monotonic_ns() - t0) / 1e6;
    printf("RUN_MS=%.6f\n", ms);
  }
  printf("CHECKSUM=%016llx\n", (unsigned long long)last);
#ifdef _WIN32
  WSACleanup();
#endif
  return 0;
}
