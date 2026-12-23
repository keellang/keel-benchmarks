#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <winsock2.h>
#include <ws2tcpip.h>
typedef SOCKET hs_sock_t;
#define HS_INVALID (-1)
static void hs_net_init(void) {
  static int inited = 0;
  if (!inited) {
    WSADATA wsa;
    WSAStartup(MAKEWORD(2, 2), &wsa);
    inited = 1;
  }
}
static void hs_close_raw(hs_sock_t s) { closesocket(s); }
#else
#include <arpa/inet.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <sys/socket.h>
#include <unistd.h>
typedef int hs_sock_t;
#define HS_INVALID (-1)
static void hs_net_init(void) {}
static void hs_close_raw(hs_sock_t s) { close(s); }
#endif

static void hs_nodelay(hs_sock_t s) {
  int one = 1;
  setsockopt(s, IPPROTO_TCP, TCP_NODELAY, (const char *)&one, sizeof(one));
}

int64_t hs_tcp_listen(int32_t backlog, int32_t *out_port) {
  hs_net_init();
  hs_sock_t s = socket(AF_INET, SOCK_STREAM, 0);
  if ((int64_t)s < 0) return HS_INVALID;
  struct sockaddr_in addr;
  memset(&addr, 0, sizeof(addr));
  addr.sin_family = AF_INET;
  addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
  addr.sin_port = 0;
  if (bind(s, (struct sockaddr *)&addr, sizeof(addr)) != 0 || listen(s, backlog) != 0) {
    hs_close_raw(s);
    return HS_INVALID;
  }
#ifdef _WIN32
  int alen = sizeof(addr);
#else
  socklen_t alen = sizeof(addr);
#endif
  if (getsockname(s, (struct sockaddr *)&addr, &alen) != 0) {
    hs_close_raw(s);
    return HS_INVALID;
  }
  *out_port = (int32_t)ntohs(addr.sin_port);
  return (int64_t)s;
}

int64_t hs_tcp_accept(int64_t listener) {
  hs_sock_t s = accept((hs_sock_t)listener, NULL, NULL);
  if ((int64_t)s < 0) return HS_INVALID;
  hs_nodelay(s);
  return (int64_t)s;
}

int64_t hs_tcp_connect(int32_t port) {
  hs_net_init();
  hs_sock_t s = socket(AF_INET, SOCK_STREAM, 0);
  if ((int64_t)s < 0) return HS_INVALID;
  struct sockaddr_in addr;
  memset(&addr, 0, sizeof(addr));
  addr.sin_family = AF_INET;
  addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
  addr.sin_port = htons((uint16_t)port);
  if (connect(s, (struct sockaddr *)&addr, sizeof(addr)) != 0) {
    hs_close_raw(s);
    return HS_INVALID;
  }
  hs_nodelay(s);
  return (int64_t)s;
}

int32_t hs_tcp_io_all(int64_t sock, uint8_t *buf, int32_t len, int32_t is_write) {
  int32_t off = 0;
  while (off < len) {
    int k = is_write ? (int)send((hs_sock_t)sock, (const char *)(buf + off), len - off, 0)
                     : (int)recv((hs_sock_t)sock, (char *)(buf + off), len - off, 0);
    if (k <= 0) return -1;
    off += k;
  }
  return 0;
}

void hs_tcp_close(int64_t sock) {
  hs_close_raw((hs_sock_t)sock);
}
