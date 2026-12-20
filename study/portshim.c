/* Port-remap preload shim for parallel study runs.
 * The unmodified fingerpaint.py binds/connects 127.0.0.1:7979-7981.
 * Setting FP_PORT_OFFSET=N shifts only those loopback ports by N so
 * multiple copies can run concurrently without sharing sockets. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <netinet/in.h>
#include <arpa/inet.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>

static int remap_port(int port) {
    const char *e = getenv("FP_PORT_OFFSET");
    if (!e || !*e) return port;
    int off = atoi(e);
    if (off <= 0) return port;
    if (port >= 7979 && port <= 7981) return port + off;
    return port;
}

int bind(int sockfd, const struct sockaddr *addr, socklen_t addrlen) {
    static int (*real_bind)(int, const struct sockaddr *, socklen_t) = NULL;
    if (!real_bind) real_bind = dlsym(RTLD_NEXT, "bind");
    if (addr && addr->sa_family == AF_INET && addrlen >= sizeof(struct sockaddr_in)) {
        struct sockaddr_in copy;
        memcpy(&copy, addr, sizeof(copy));
        if (copy.sin_addr.s_addr == htonl(INADDR_LOOPBACK)) {
            int p = ntohs(copy.sin_port);
            int np = remap_port(p);
            if (np != p) {
                copy.sin_port = htons((uint16_t)np);
                return real_bind(sockfd, (const struct sockaddr *)&copy, addrlen);
            }
        }
    }
    return real_bind(sockfd, addr, addrlen);
}

int connect(int sockfd, const struct sockaddr *addr, socklen_t addrlen) {
    static int (*real_connect)(int, const struct sockaddr *, socklen_t) = NULL;
    if (!real_connect) real_connect = dlsym(RTLD_NEXT, "connect");
    if (addr && addr->sa_family == AF_INET && addrlen >= sizeof(struct sockaddr_in)) {
        struct sockaddr_in copy;
        memcpy(&copy, addr, sizeof(copy));
        if (copy.sin_addr.s_addr == htonl(INADDR_LOOPBACK)) {
            int p = ntohs(copy.sin_port);
            int np = remap_port(p);
            if (np != p) {
                copy.sin_port = htons((uint16_t)np);
                return real_connect(sockfd, (const struct sockaddr *)&copy, addrlen);
            }
        }
    }
    return real_connect(sockfd, addr, addrlen);
}
