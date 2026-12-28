// POSIX socket ABI only. One connection per request; no remote bind option.
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>

// Both local servers finish the request in
// progress before stopping; never touch the store from a signal handler.
static volatile sig_atomic_t interrupted;
static void interrupt_viewer(int sig) { (void)sig; interrupted = 1; }
#include <stdint.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <unistd.h>

static int32_t listen_local(uint64_t port) {
    if ((port && port < 1024) || port > 65535) return -1;
    int s = socket(AF_INET, SOCK_STREAM, 0);
    if (s < 0) return -1;
    struct sockaddr_in addr = {0};
    addr.sin_family = AF_INET;
    addr.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    addr.sin_port = htons(port);
    if (bind(s, (struct sockaddr *)&addr, sizeof(addr)) || listen(s, 8)) {
        close(s);
        return -1;
    }
    struct sigaction action = {0};
    action.sa_handler = interrupt_viewer;
    sigemptyset(&action.sa_mask);
    int flags = fcntl(s, F_GETFL);
    if (flags < 0 || fcntl(s, F_SETFL, flags | O_NONBLOCK) < 0 ||
        sigaction(SIGINT, &action, NULL) < 0) {
        close(s);
        return -1;
    }
    return s;
}
int32_t cortex_listen(uint64_t port) {
    return port ? listen_local(port) : -1;
}
int32_t cortex_service_listen(uint64_t port, uint64_t *actual, size_t count) {
    if (count!=1) return -1;
    int fd=listen_local(port);
    if (fd<0) return -1;
    struct sockaddr_in addr={0};
    socklen_t len=sizeof addr;
    if (getsockname(fd,(struct sockaddr *)&addr,&len)<0) {
        close(fd);
        return -1;
    }
    *actual=ntohs(addr.sin_port);
    return fd;
}
int32_t cortex_accept(int32_t s) {
    int fd;
    struct pollfd pending = {.fd = s, .events = POLLIN};
    for (;;) {
        if (interrupted) { close(s); return -2; }
        int ready = poll(&pending, 1, 250);
        if (!ready || (ready < 0 && errno == EINTR)) continue;
        if (ready < 0 || !(pending.revents & POLLIN)) return -1;
        fd = accept(s, NULL, NULL);
        if (fd >= 0) break;
        if (errno != EINTR && errno != EAGAIN && errno != EWOULDBLOCK) return -1;
    }
    // BSD sockets may inherit the listener's flags.
    int flags = fcntl(fd, F_GETFL);
    if (flags < 0 || fcntl(fd, F_SETFL, flags & ~O_NONBLOCK) < 0) {
        close(fd);
        return -1;
    }
    struct timeval timeout = {2,0};
#ifdef SO_NOSIGPIPE
    int yes = 1;
    if (setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &yes, sizeof(yes))) {
        close(fd);
        return -1;
    }
#endif
    if (setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &timeout, sizeof(timeout)) ||
        setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &timeout, sizeof(timeout))) {
        close(fd);
        return -1;
    }
    return fd;
}
int32_t cortex_receive(int32_t fd, unsigned char *buf, size_t n) {
    return (int32_t)recv(fd, buf, n, 0);
}
int32_t cortex_finish(int32_t fd, const unsigned char *data, size_t n) {
    while (n) {
#ifdef MSG_NOSIGNAL
        ssize_t sent = send(fd, data, n, MSG_NOSIGNAL);
#else
        ssize_t sent = send(fd, data, n, 0);
#endif
        if (sent <= 0) break;
        n -= (size_t)sent;
        data += sent;
    }
    return close(fd);
}

#include <time.h>
#include <stdio.h>
int64_t cortex_service_now(void) { return time(NULL); }
int32_t cortex_service_start(void) {
    struct sigaction action = {0};
    action.sa_handler = interrupt_viewer;
    sigemptyset(&action.sa_mask);
    sigaction(SIGINT, &action, NULL);
    sigaction(SIGTERM, &action, NULL);
    signal(SIGHUP,SIG_IGN); // service reads auth and assets afresh per request
    return isatty(STDOUT_FILENO);
}
int32_t cortex_service_pause(uint64_t ms) {
    fflush(stdout);
    while (!interrupted && ms) {
        int step = ms > 50 ? 50 : (int)ms;
        poll(NULL,0,step);
        ms -= step;
    }
    return interrupted;
}
