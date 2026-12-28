// Bridge the borrowed SQLite buffer and destructor callback to Blood slices.
#define _POSIX_C_SOURCE 200809L
#ifdef __APPLE__
#define _DARWIN_C_SOURCE 1
#endif
#include <stdint.h>
#include <string.h>
#include <limits.h>
#include <time.h>
#include <stdlib.h>
#include <stdio.h>

// Launch-only diagnostic stream. Never open a caller-specified path.
int32_t cortex_trace_enabled(void) {
    const char *option = getenv("CORTEX_BLOOD_TRACE");
    return option && !strcmp(option, "stderr");
}
int32_t cortex_trace_line(const unsigned char *line, size_t n) {
    if (!cortex_trace_enabled() || !n || memchr(line, '\n', n)) return 0;
    return fwrite(line, 1, n, stderr) == n && fputc('\n', stderr) != EOF;
}
uint64_t cortex_monotonic_us(void) {
    struct timespec ts;
    if (clock_gettime(CLOCK_MONOTONIC, &ts)) return 0;
    return (uint64_t)ts.tv_sec * 1000000ULL + (uint64_t)ts.tv_nsec / 1000;
}
#ifdef __APPLE__
extern unsigned char *CC_SHA256(const void *, unsigned int, unsigned char *);
#else
extern unsigned char *SHA256(const unsigned char *, size_t, unsigned char *);
#endif
int32_t cortex_digest(const unsigned char *input, size_t n, unsigned char *out, size_t size) {
    if (n > INT_MAX || size != 32) return 0;
    if (!n) input = (const unsigned char *)"";
#ifdef __APPLE__
    return CC_SHA256(input, (unsigned int)n, out) != NULL;
#else
    return SHA256(input, n, out) != NULL;
#endif
}
// Verify a supplied offline artifact without loading it as code or following
// a final symlink. Only exact sizes of the two pinned files are accepted.
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
#include <errno.h>
int32_t cortex_model_digest(const unsigned char *path, size_t n, uint64_t expected,
                            unsigned char *out, size_t size) {
    if (!n || path[0] != '/' || path[n-1] || strlen((const char *)path) != n-1 ||
        (expected != 66465124 && expected != 711396)) return 0;
    int fd = open((const char *)path, O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0) return 0;
    struct stat st;
    int ok = 0;
    unsigned char *bytes = NULL;
    if (fstat(fd, &st) || !S_ISREG(st.st_mode) || st.st_size != (off_t)expected) goto done;
    bytes = malloc(expected);
    if (!bytes) goto done;
    for (size_t pos = 0; pos < expected;) {
        ssize_t got = read(fd, bytes + pos, expected - pos);
        if (got < 0 && errno == EINTR) continue;
        if (got <= 0) goto done;
        pos += got;
    }
    unsigned char extra;
    if (read(fd, &extra, 1) == 0) ok = cortex_digest(bytes, expected, out, size);
done:
    free(bytes);
    close(fd);
    return ok;
}
typedef struct sqlite3_stmt sqlite3_stmt;
extern int sqlite3_file_control(void *, const char *, int, void *);
int32_t cortex_same_file(void *db) {
    int moved = 1;
    // SQLITE_FCNTL_HAS_MOVED (20); unsupported VFS must not reuse the handle.
    return sqlite3_file_control(db, "main", 20, &moved) == 0 && !moved;
}
extern int sqlite3_bind_text(sqlite3_stmt *, int, const char *, int, void (*)(void *));
extern const unsigned char *sqlite3_column_text(sqlite3_stmt *, int);
extern int sqlite3_column_bytes(sqlite3_stmt *, int);
extern const void *sqlite3_column_blob(sqlite3_stmt *, int);
extern int sqlite3_column_type(sqlite3_stmt *, int);
// Only the borrowed blob copy crosses the ABI. Decode little-endian float32
// without aliasing or assuming SQLite's blob pointer alignment.
int32_t cortex_vector(sqlite3_stmt *stmt, float *out, size_t n) {
    if (n != 384 || sizeof(float)!=4 || sqlite3_column_type(stmt,1)!=4) return 0;
    const unsigned char *p=sqlite3_column_blob(stmt,1);
    if (!p || sqlite3_column_bytes(stmt,1)!=1536) return 0;
    for (size_t i=0; i<n; ++i,p+=4) {
        uint32_t bits=p[0] | ((uint32_t)p[1]<<8) | ((uint32_t)p[2]<<16) | ((uint32_t)p[3]<<24);
        memcpy(out+i,&bits,4);
    }
    return 1;
}
int32_t cortex_bind(sqlite3_stmt *stmt, const char *value, size_t n) {
    if (n > INT_MAX) return 18;
    return sqlite3_bind_text(stmt, 1, n ? value : "", (int)n, (void (*)(void *))-1);
}
int32_t cortex_copy(sqlite3_stmt *stmt, unsigned char *out, size_t size) {
    const unsigned char *src = sqlite3_column_text(stmt, 0);
    if (!src || size != (size_t)sqlite3_column_bytes(stmt, 0)) return 0;
    memcpy(out, src, size);
    return 1;
}

// Bind the normalized vector as little-endian float32, matching cortex_vector.
extern int sqlite3_bind_blob(sqlite3_stmt *, int, const void *, int, void (*)(void *));
int32_t cortex_bind_vector(sqlite3_stmt *stmt, const float *v, size_t n) {
    if (n != 384 || sizeof(float) != 4) return 20;
    unsigned char bytes[1536];
    for (size_t i = 0; i < n; ++i) {
        uint32_t bits;
        memcpy(&bits, v+i, 4);
        for (unsigned j = 0; j < 4; ++j) bytes[i*4+j] = (unsigned char)(bits >> (8*j));
    }
    return sqlite3_bind_blob(stmt, 2, bytes, sizeof bytes, (void (*)(void *))-1);
}
