/*
 * Benchmark 11: Async-Heavy Native OS Event-Loop Reactor (ZERO libuv)
 * - Windows: Winsock2 non-blocking sockets + WSAPoll + monotonic timer queue
 * - macOS:   POSIX O_NONBLOCK sockets + kqueue/kevent + monotonic timer queue
 * - Linux:   POSIX O_NONBLOCK sockets + epoll_create1/epoll_wait + monotonic timer queue
 */
#include <errno.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#if defined(_WIN32)
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <winsock2.h>
#include <ws2tcpip.h>
typedef SOCKET sock_t;
#define CLOSESOCK closesocket
static void set_nonblock(sock_t s) {
  u_long one = 1;
  ioctlsocket(s, FIONBIO, &one);
}
static int last_sock_err(void) {
  return WSAGetLastError();
}
static int is_wouldblock(void) {
  int e = WSAGetLastError();
  return e == WSAEWOULDBLOCK || e == WSAEINPROGRESS || e == WSAEINTR;
}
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
#include <fcntl.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <sys/resource.h>
#include <sys/socket.h>
#include <unistd.h>
#if defined(__APPLE__)
#include <sys/event.h>
#include <sys/time.h>
#else
#include <sys/epoll.h>
#endif
typedef int sock_t;
#define INVALID_SOCKET (-1)
#define CLOSESOCK close
static void set_nonblock(sock_t s) {
  int fl = fcntl(s, F_GETFL, 0);
  if (fl >= 0) fcntl(s, F_SETFL, fl | O_NONBLOCK);
}
static int last_sock_err(void) {
  return errno;
}
static int is_wouldblock(void) {
  return errno == EAGAIN || errno == EWOULDBLOCK || errno == EINPROGRESS || errno == EINTR;
}
static uint64_t monotonic_ns(void) {
  struct timespec ts;
  clock_gettime(CLOCK_MONOTONIC, &ts);
  return (uint64_t)ts.tv_sec * 1000000000ULL + (uint64_t)ts.tv_nsec;
}
static void raise_nofile_limit(int min_fds) {
  struct rlimit rl;
  if (getrlimit(RLIMIT_NOFILE, &rl) != 0) return;
  rlim_t target = (rlim_t)(min_fds > 4096 ? min_fds : 4096);
  if (rl.rlim_cur >= target) return;
  if (rl.rlim_max != RLIM_INFINITY && target > rl.rlim_max) target = rl.rlim_max;
  if (target <= rl.rlim_cur) return;
  struct rlimit next = { target, rl.rlim_max };
  if (setrlimit(RLIMIT_NOFILE, &next) != 0 && target > (rlim_t)min_fds) {
    next.rlim_cur = (rlim_t)min_fds;
    if (rl.rlim_max != RLIM_INFINITY && next.rlim_cur > rl.rlim_max) next.rlim_cur = rl.rlim_max;
    (void)setrlimit(RLIMIT_NOFILE, &next);
  }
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

enum {
  ROLE_LISTEN = 0,
  ROLE_CLIENT = 1,
  ROLE_SERVER = 2,
};

typedef struct {
  sock_t fd;
  int role;
  int id;
  int round;     /* 0..3 */
  int phase;     /* client: 0=connecting, 1=writing, 2=reading, 3=done; server: 0=reading, 1=writing, 2=done */
  int off;
  uint8_t buf[32];
  uint64_t xor_acc;
} conn_t;

typedef struct {
  int tid;
  uint64_t deadline_ns;
  int done;
} timer_task_t;

static void fill_client_req(conn_t *c) {
  for (int w = 0; w < 4; w++) {
    uint64_t v = splitmix64(((uint64_t)c->id << 12) ^ ((uint64_t)c->round << 4) ^ (uint64_t)w ^ 0x77ULL);
    memcpy(c->buf + w * 8, &v, 8);
  }
  c->off = 0;
}

static void step_client(conn_t *c, int *clients_done, uint64_t *sock_xor) {
  for (;;) {
    if (c->phase == 0) {
      int err = 0;
      socklen_t len = sizeof(err);
      getsockopt(c->fd, SOL_SOCKET, SO_ERROR, (char *)&err, &len);
      if (err != 0) return;
      c->phase = 1;
      fill_client_req(c);
    }
    if (c->phase == 1) {
      while (c->off < 32) {
        int n = (int)send(c->fd, (const char *)(c->buf + c->off), 32 - c->off, 0);
        if (n > 0) {
          c->off += n;
        } else if (n < 0 && is_wouldblock()) {
          return;
        } else {
          return;
        }
      }
      c->phase = 2;
      c->off = 0;
    }
    if (c->phase == 2) {
      while (c->off < 32) {
        int n = (int)recv(c->fd, (char *)(c->buf + c->off), 32 - c->off, 0);
        if (n > 0) {
          c->off += n;
        } else if (n < 0 && is_wouldblock()) {
          return;
        } else {
          return;
        }
      }
      for (int w = 0; w < 4; w++) {
        uint64_t v;
        memcpy(&v, c->buf + w * 8, 8);
        c->xor_acc ^= v;
      }
      c->round++;
      if (c->round >= 4) {
        *sock_xor ^= c->xor_acc;
        CLOSESOCK(c->fd);
        c->fd = INVALID_SOCKET;
        c->phase = 3;
        (*clients_done)++;
        return;
      }
      c->phase = 1;
      fill_client_req(c);
    }
  }
}

static void step_server(conn_t *c, int *servers_done) {
  for (;;) {
    if (c->phase == 0) {
      while (c->off < 32) {
        int n = (int)recv(c->fd, (char *)(c->buf + c->off), 32 - c->off, 0);
        if (n > 0) {
          c->off += n;
        } else if (n < 0 && is_wouldblock()) {
          return;
        } else {
          CLOSESOCK(c->fd);
          c->fd = INVALID_SOCKET;
          c->phase = 2;
          (*servers_done)++;
          return;
        }
      }
      for (int w = 0; w < 4; w++) {
        uint64_t v;
        memcpy(&v, c->buf + w * 8, 8);
        v ^= 0xa5a5a5a5a5a5a5a5ULL;
        memcpy(c->buf + w * 8, &v, 8);
      }
      c->phase = 1;
      c->off = 0;
    }
    if (c->phase == 1) {
      while (c->off < 32) {
        int n = (int)send(c->fd, (const char *)(c->buf + c->off), 32 - c->off, 0);
        if (n > 0) {
          c->off += n;
        } else if (n < 0 && is_wouldblock()) {
          return;
        } else {
          CLOSESOCK(c->fd);
          c->fd = INVALID_SOCKET;
          c->phase = 2;
          (*servers_done)++;
          return;
        }
      }
      c->round++;
      if (c->round >= 4) {
        CLOSESOCK(c->fd);
        c->fd = INVALID_SOCKET;
        c->phase = 2;
        (*servers_done)++;
        return;
      }
      c->phase = 0;
      c->off = 0;
    }
  }
}

static int want_read(const conn_t *c) {
  if (c->fd == INVALID_SOCKET) return 0;
  if (c->role == ROLE_LISTEN) return 1;
  if (c->role == ROLE_CLIENT) return c->phase == 2;
  return c->phase == 0;
}

static int want_write(const conn_t *c) {
  if (c->fd == INVALID_SOCKET) return 0;
  if (c->role == ROLE_CLIENT) return c->phase == 0 || c->phase == 1;
  if (c->role == ROLE_SERVER) return c->phase == 1;
  return 0;
}

static uint64_t run_once(int num_tasks) {
  int sock_tasks = num_tasks / 4;
  if (sock_tasks < 1) sock_tasks = 1;
  int timer_tasks = num_tasks - sock_tasks;

  sock_t listener = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
  int one = 1;
  setsockopt(listener, SOL_SOCKET, SO_REUSEADDR, (const char *)&one, sizeof(one));
  set_nonblock(listener);
  struct sockaddr_in addr;
  memset(&addr, 0, sizeof(addr));
  addr.sin_family = AF_INET;
  addr.sin_port = 0;
  inet_pton(AF_INET, "127.0.0.1", &addr.sin_addr);
  bind(listener, (struct sockaddr *)&addr, sizeof(addr));
  listen(listener, sock_tasks > 128 ? sock_tasks : 128);
  socklen_t alen = sizeof(addr);
  getsockname(listener, (struct sockaddr *)&addr, &alen);

  int total_slots = 1 + sock_tasks * 2;
  conn_t *conns = (conn_t *)calloc((size_t)total_slots, sizeof(conn_t));
  for (int i = 0; i < total_slots; i++) conns[i].fd = INVALID_SOCKET;
  conns[0].fd = listener;
  conns[0].role = ROLE_LISTEN;

  /* Launch all sock_tasks non-blocking client connections simultaneously */
  for (int i = 0; i < sock_tasks; i++) {
    sock_t s = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    if (s == INVALID_SOCKET) {
      fprintf(stderr, "11_async_heavy: socket() failed on client %d (err=%d)\n", i, last_sock_err());
      exit(1);
    }
    set_nodelay(s);
    set_nonblock(s);
    int rc = connect(s, (struct sockaddr *)&addr, sizeof(addr));
    conn_t *c = &conns[1 + i];
    c->fd = s;
    c->role = ROLE_CLIENT;
    c->id = i;
    c->round = 0;
    if (rc == 0) {
      c->phase = 1;
      fill_client_req(c);
    } else {
      c->phase = 0;
    }
  }

  /* Initialize monotonic timer queue for timer_tasks */
  timer_task_t *timers = (timer_task_t *)calloc((size_t)(timer_tasks > 0 ? timer_tasks : 1), sizeof(timer_task_t));
  uint64_t start_ns = monotonic_ns();
  for (int i = 0; i < timer_tasks; i++) {
    timers[i].tid = i;
    timers[i].deadline_ns = (i % 16 == 0) ? (start_ns + 1000000ULL) : start_ns;
    timers[i].done = 0;
  }

  int accepted = 0;
  int clients_done = 0;
  int servers_done = 0;
  int timers_done = 0;
  uint64_t sock_xor = 0;
  uint64_t timer_xor = 0;

#if defined(_WIN32)
  WSAPOLLFD *pfds = (WSAPOLLFD *)calloc((size_t)total_slots, sizeof(WSAPOLLFD));
  int *slot_map = (int *)calloc((size_t)total_slots, sizeof(int));
#elif defined(__APPLE__)
  int kq = kqueue();
  struct kevent *kevs = (struct kevent *)calloc((size_t)(total_slots * 2), sizeof(struct kevent));
#else
  int ep = epoll_create1(0);
  struct epoll_event *eevs = (struct epoll_event *)calloc((size_t)total_slots, sizeof(struct epoll_event));
  uint32_t *ep_mask = (uint32_t *)calloc((size_t)total_slots, sizeof(uint32_t));
#endif

  while (clients_done < sock_tasks || servers_done < sock_tasks || timers_done < timer_tasks) {
    /* Fire due timers */
    uint64_t now = monotonic_ns();
    int timeout_ms = 5;
    if (timers_done < timer_tasks) {
      uint64_t min_wait_ns = UINT64_MAX;
      for (int i = 0; i < timer_tasks; i++) {
        if (timers[i].done) continue;
        if (now >= timers[i].deadline_ns) {
          timers[i].done = 1;
          timers_done++;
          timer_xor ^= splitmix64((uint64_t)timers[i].tid * 131ULL + 0x55ULL);
        } else {
          uint64_t diff = timers[i].deadline_ns - now;
          if (diff < min_wait_ns) min_wait_ns = diff;
        }
      }
      if (min_wait_ns != UINT64_MAX) {
        int ms = (int)((min_wait_ns + 999999ULL) / 1000000ULL);
        if (ms < 1) ms = 1;
        if (ms < timeout_ms) timeout_ms = ms;
      }
    }
    if (clients_done >= sock_tasks && servers_done >= sock_tasks) {
      if (timers_done >= timer_tasks) break;
#if defined(_WIN32)
      Sleep((DWORD)timeout_ms);
#else
      struct timespec ts = {0, (long)timeout_ms * 1000000L};
      nanosleep(&ts, NULL);
#endif
      continue;
    }

#if defined(_WIN32)
    int nfds = 0;
    for (int i = 0; i < total_slots; i++) {
      if (i == 0 && accepted >= sock_tasks) continue;
      int wr = want_read(&conns[i]);
      int ww = want_write(&conns[i]);
      if (!wr && !ww) continue;
      pfds[nfds].fd = conns[i].fd;
      pfds[nfds].events = (short)((wr ? POLLRDNORM : 0) | (ww ? POLLWRNORM : 0));
      pfds[nfds].revents = 0;
      slot_map[nfds] = i;
      nfds++;
    }
    if (nfds == 0) continue;
    int ready = WSAPoll(pfds, (ULONG)nfds, timeout_ms);
    if (ready <= 0) continue;
    for (int p = 0; p < nfds; p++) {
      if (!pfds[p].revents) continue;
      int idx = slot_map[p];
      conn_t *c = &conns[idx];
      if (c->role == ROLE_LISTEN) {
        while (accepted < sock_tasks) {
          sock_t s = accept(listener, NULL, NULL);
          if (s == INVALID_SOCKET) {
            if (!is_wouldblock()) {
              fprintf(stderr, "11_async_heavy: accept() failed at %d/%d (err=%d)\n", accepted, sock_tasks, last_sock_err());
              exit(1);
            }
            break;
          }
          set_nodelay(s);
          set_nonblock(s);
          conn_t *sc = &conns[1 + sock_tasks + accepted];
          sc->fd = s;
          sc->role = ROLE_SERVER;
          sc->id = accepted;
          sc->round = 0;
          sc->phase = 0;
          sc->off = 0;
          accepted++;
          step_server(sc, &servers_done);
        }
      } else if (c->role == ROLE_CLIENT) {
        step_client(c, &clients_done, &sock_xor);
      } else if (c->role == ROLE_SERVER) {
        step_server(c, &servers_done);
      }
    }
#elif defined(__APPLE__)
    int nchg = 0;
    for (int i = 0; i < total_slots; i++) {
      if (i == 0 && accepted >= sock_tasks) continue;
      if (want_read(&conns[i])) {
        EV_SET(&kevs[nchg++], conns[i].fd, EVFILT_READ, EV_ADD | EV_ONESHOT, 0, 0, (void *)(intptr_t)i);
      }
      if (want_write(&conns[i])) {
        EV_SET(&kevs[nchg++], conns[i].fd, EVFILT_WRITE, EV_ADD | EV_ONESHOT, 0, 0, (void *)(intptr_t)i);
      }
    }
    struct timespec ts = {0, (long)timeout_ms * 1000000L};
    int nev = kevent(kq, kevs, nchg, kevs, total_slots * 2, &ts);
    for (int e = 0; e < nev; e++) {
      int idx = (int)(intptr_t)kevs[e].udata;
      conn_t *c = &conns[idx];
      if (c->fd == INVALID_SOCKET) continue;
      if (c->role == ROLE_LISTEN) {
        while (accepted < sock_tasks) {
          sock_t s = accept(listener, NULL, NULL);
          if (s == INVALID_SOCKET) {
            if (!is_wouldblock()) {
              fprintf(stderr, "11_async_heavy: accept() failed at %d/%d (err=%d)\n", accepted, sock_tasks, last_sock_err());
              exit(1);
            }
            break;
          }
          set_nodelay(s);
          set_nonblock(s);
          conn_t *sc = &conns[1 + sock_tasks + accepted];
          sc->fd = s;
          sc->role = ROLE_SERVER;
          sc->id = accepted;
          sc->round = 0;
          sc->phase = 0;
          sc->off = 0;
          accepted++;
          step_server(sc, &servers_done);
        }
      } else if (c->role == ROLE_CLIENT) {
        step_client(c, &clients_done, &sock_xor);
      } else if (c->role == ROLE_SERVER) {
        step_server(c, &servers_done);
      }
    }
#else
    for (int i = 0; i < total_slots; i++) {
      uint32_t want = 0;
      if (!(i == 0 && accepted >= sock_tasks)) {
        if (want_read(&conns[i])) want |= EPOLLIN;
        if (want_write(&conns[i])) want |= EPOLLOUT;
      }
      if (want != ep_mask[i]) {
        if (conns[i].fd != INVALID_SOCKET) {
          struct epoll_event ev;
          ev.events = want;
          ev.data.u32 = (uint32_t)i;
          if (want == 0) {
            epoll_ctl(ep, EPOLL_CTL_DEL, conns[i].fd, NULL);
          } else if (ep_mask[i] == 0) {
            epoll_ctl(ep, EPOLL_CTL_ADD, conns[i].fd, &ev);
          } else {
            epoll_ctl(ep, EPOLL_CTL_MOD, conns[i].fd, &ev);
          }
        }
        ep_mask[i] = want;
      }
    }
    int nev = epoll_wait(ep, eevs, total_slots, timeout_ms);
    for (int e = 0; e < nev; e++) {
      int idx = (int)eevs[e].data.u32;
      conn_t *c = &conns[idx];
      if (c->fd == INVALID_SOCKET) continue;
      if (c->role == ROLE_LISTEN) {
        while (accepted < sock_tasks) {
          sock_t s = accept(listener, NULL, NULL);
          if (s == INVALID_SOCKET) {
            if (!is_wouldblock()) {
              fprintf(stderr, "11_async_heavy: accept() failed at %d/%d (err=%d)\n", accepted, sock_tasks, last_sock_err());
              exit(1);
            }
            break;
          }
          set_nodelay(s);
          set_nonblock(s);
          conn_t *sc = &conns[1 + sock_tasks + accepted];
          sc->fd = s;
          sc->role = ROLE_SERVER;
          sc->id = accepted;
          sc->round = 0;
          sc->phase = 0;
          sc->off = 0;
          accepted++;
          step_server(sc, &servers_done);
        }
      } else if (c->role == ROLE_CLIENT) {
        step_client(c, &clients_done, &sock_xor);
      } else if (c->role == ROLE_SERVER) {
        step_server(c, &servers_done);
      }
    }
#endif
  }

#if defined(_WIN32)
  free(pfds);
  free(slot_map);
#elif defined(__APPLE__)
  close(kq);
  free(kevs);
#else
  close(ep);
  free(eevs);
  free(ep_mask);
#endif
  if (listener != INVALID_SOCKET) CLOSESOCK(listener);
  free(conns);
  free(timers);

  return sock_xor ^ timer_xor ^ splitmix64((uint64_t)num_tasks * 7919ULL + 17ULL);
}

int main(int argc, char **argv) {
#ifdef _WIN32
  WSADATA wsa;
  WSAStartup(MAKEWORD(2, 2), &wsa);
#endif
  int warmup = argc > 1 ? atoi(argv[1]) : 1;
  int runs = argc > 2 ? atoi(argv[2]) : 3;
  int num_tasks = argc > 3 ? atoi(argv[3]) : 64;
#if !defined(_WIN32)
  raise_nofile_limit((num_tasks / 4) * 2 + 64);
#endif
  uint64_t last = 0;
  for (int w = 0; w < warmup; w++) last = run_once(num_tasks);
  for (int r = 0; r < runs; r++) {
    uint64_t t0 = monotonic_ns();
    last = run_once(num_tasks);
    double ms = (double)(monotonic_ns() - t0) / 1e6;
    printf("RUN_MS=%.6f\n", ms);
  }
  printf("CHECKSUM=%016llx\n", (unsigned long long)last);
#ifdef _WIN32
  WSACleanup();
#endif
  return 0;
}
