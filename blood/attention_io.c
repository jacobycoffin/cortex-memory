// Single child, one outstanding frame. Never fork an initialized SQLite or
// ONNX runtime. No shell, query arguments, temporary files or network socket.
#define _GNU_SOURCE
#ifdef __APPLE__
#define _DARWIN_C_SOURCE
#include <mach-o/dyld.h>
#endif
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <poll.h>
#include <signal.h>
#include <spawn.h>
#include <stdint.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <unistd.h>

extern char **environ;
extern uint64_t cortex_monotonic_us(void);
static pid_t child;
static int channel = -1;

int32_t cortex_worker_stop(void) {
    if (channel >= 0) close(channel);
    channel = -1;
    if (child > 0) {
        kill(child, SIGKILL);
        while (waitpid(child, NULL, 0) < 0 && errno == EINTR) {}
        child = 0;
    }
    return 0;
}

static int launch(const char *db) {
    char exe[PATH_MAX];
#ifdef __APPLE__
    uint32_t size = sizeof exe;
    if (_NSGetExecutablePath(exe, &size)) return 0;
#else
    strcpy(exe, "/proc/self/exe");
#endif
    int fd[2];
    if (socketpair(AF_UNIX, SOCK_STREAM, 0, fd)) return 0;
    int ok = 0;
    posix_spawn_file_actions_t actions;
    if (fd[0] < 3 || fd[1] < 3 || posix_spawn_file_actions_init(&actions)) goto done;
    char *argv[] = {exe, "--attention-worker", (char *)db, NULL};
    pid_t pid;
#ifdef __APPLE__
    int on = 1;
    if (setsockopt(fd[0], SOL_SOCKET, SO_NOSIGPIPE, &on, sizeof on)) goto cleanup;
#endif
    if (fcntl(fd[0], F_SETFL, O_NONBLOCK) ||
        posix_spawn_file_actions_addclose(&actions, fd[0]) ||
        posix_spawn_file_actions_adddup2(&actions, fd[1], STDIN_FILENO) ||
        posix_spawn_file_actions_adddup2(&actions, fd[1], STDOUT_FILENO) ||
        posix_spawn_file_actions_addclose(&actions, fd[1]) ||
        posix_spawn(&pid, exe, &actions, NULL, argv, environ)) goto cleanup;
    channel = fd[0];
    child = pid;
    ok = 1;
cleanup:
    posix_spawn_file_actions_destroy(&actions);
done:
    if (!ok) close(fd[0]);
    close(fd[1]);
    return ok;
}

int32_t cortex_worker_submit(const char *db, const uint8_t *line, size_t len) {
    if (!len || len > 8193 || line[len-1] != '\n' || memchr(line, '\n', len-1)) return 0;
    if (channel < 0 && !launch(db)) return 0;
    int flags = 0;
#ifndef __APPLE__
    flags = MSG_NOSIGNAL;
#endif
    if (send(channel, line, len, flags) != (ssize_t)len) return cortex_worker_stop();
    return 1;
}

// Read a complete answer or discard the process and all partial data.
int32_t cortex_worker_take(uint64_t deadline, uint8_t *out, size_t cap) {
    size_t used = 0;
    while (channel >= 0 && used < cap) {
        uint64_t now = cortex_monotonic_us();
        if (!now || now >= deadline) break;
        struct pollfd p = {channel, POLLIN, 0};
        int ready = poll(&p, 1, (int)((deadline-now+999)/1000));
        if (ready < 0 && errno == EINTR) continue;
        if (ready <= 0) break;
        ssize_t n = read(channel, out+used, cap-used);
        if (n < 0 && (errno == EAGAIN || errno == EINTR)) continue;
        if (n <= 0) break;
        used += (size_t)n;
        if (out[used-1] == '\n' && cortex_monotonic_us() < deadline) return (int32_t)used-1;
    }
    return cortex_worker_stop();
}
