#define _GNU_SOURCE
#include "studio.h"

#include <time.h>

#include <errno.h>
#include <fcntl.h>
#include <poll.h>
#include <spawn.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>

extern char **environ;
static pid_t worker_pid = 0;

int32_t studio_worker_start(const uint8_t *argv, size_t argv_len) {
    char *args[32];
    size_t count = 0;
    static char copy[8192];
    if (argv_len == 0 || argv_len >= sizeof copy) return -E2BIG;
    memcpy(copy, argv, argv_len);
    copy[argv_len] = 0;
    for (size_t at = 0; at < argv_len && count < 31; at += strlen(copy + at) + 1) args[count++] = copy + at;
    args[count] = NULL;

    int pair[2];
    if (socketpair(AF_UNIX, SOCK_STREAM, 0, pair) != 0) return -errno;
    // The parent's end must not leak into the child, or the worker never sees
    // the window close.
    fcntl(pair[0], F_SETFD, FD_CLOEXEC);
    fcntl(pair[1], F_SETFD, FD_CLOEXEC);
    fcntl(pair[0], F_SETFL, O_NONBLOCK);
    int room = 1 << 20;
    setsockopt(pair[0], SOL_SOCKET, SO_SNDBUF, &room, sizeof room);
    setsockopt(pair[1], SOL_SOCKET, SO_SNDBUF, &room, sizeof room);
#ifdef SO_NOSIGPIPE
    int on = 1;
    setsockopt(pair[0], SOL_SOCKET, SO_NOSIGPIPE, &on, sizeof on);
#endif

    posix_spawn_file_actions_t files;
    posix_spawn_file_actions_init(&files);
    posix_spawn_file_actions_adddup2(&files, pair[1], 0);
    posix_spawn_file_actions_adddup2(&files, pair[1], 1);
    int failed = posix_spawnp(&worker_pid, args[0], &files, NULL, args, environ);
    posix_spawn_file_actions_destroy(&files);
    close(pair[1]);
    if (failed) {
        close(pair[0]);
        worker_pid = 0;
        return -failed;
    }
    return pair[0];
}

int64_t studio_worker_read(int32_t fd, uint8_t *out, size_t cap) {
    ssize_t got;
    do got = read(fd, out, cap); while (got < 0 && errno == EINTR);
    if (got > 0) return got;
    if (got < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) return 0;
    return -1;
}

int32_t studio_worker_write(int32_t fd, const uint8_t *data, size_t len) {
    int flags = 0;
#ifdef MSG_NOSIGNAL
    flags = MSG_NOSIGNAL;
#endif
    while (len) {
        ssize_t sent = send(fd, data, len, flags);
        if (sent > 0) { data += sent; len -= (size_t)sent; continue; }
        if (errno == EINTR) continue;
        if (errno != EAGAIN && errno != EWOULDBLOCK && errno != ENOBUFS) return -errno;
        struct pollfd wait = {.fd = fd, .events = POLLOUT};
        if (poll(&wait, 1, 2000) <= 0) return -EAGAIN;
    }
    return 0;
}

// Closing the socket is the only signal. The worker stops work that can be
// repeated and finishes an upload that cannot, so it must never be killed here.
void studio_worker_stop(int32_t fd) {
    close(fd);
    if (worker_pid) waitpid(worker_pid, NULL, WNOHANG);
    worker_pid = 0;
}

int64_t studio_today(void) {
    time_t now = time(NULL);
    struct tm here;
    localtime_r(&now, &here);
    int64_t y = here.tm_year + 1900, m = here.tm_mon + 1, d = here.tm_mday;
    y -= m <= 2;
    int64_t yoe = y % 400, doy = (153 * (m > 2 ? m - 3 : m + 9) + 2) / 5 + d - 1;
    return y / 400 * 146097 + yoe * 365 + yoe / 4 - yoe / 100 + doy - 719468;
}
