// POSIX socket ABI only. One connection per request; no remote bind option.
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>

// Only the standalone dashboard calls cortex_listen. Finish the request in
// progress before stopping; never touch the store from a signal handler.
static volatile sig_atomic_t interrupted;
static void interrupt_viewer(int sig) { (void)sig; interrupted = 1; }
#include <stdint.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <unistd.h>

int32_t cortex_listen(uint64_t port) {
    if (port < 1024 || port > 65535) return -1;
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
