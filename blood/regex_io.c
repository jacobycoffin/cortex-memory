// POSIX regex ABI only. Return the first capture offset + 1 (or whole match).
#include <regex.h>
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#include <stdlib.h>

static int compile_rule(regex_t *rx, const char *pattern) {
    int flags = REG_EXTENDED | REG_ICASE;
#ifdef __APPLE__
    // Darwin requires enhanced syntax for GNU-style zero-width word boundaries.
    // Keep ordinary ERE rules unchanged and preserve capture numbering.
    if (strstr(pattern, "\\b")) flags |= REG_ENHANCED;
#endif
    return regcomp(rx, pattern, flags);
}

// Capture 1 is the left boundary; capture 2 is the span. Leave any
// right boundary available for the next match, even on adjacent words.
int32_t cortex_spans(const char *pattern, const char *s, uint64_t *out, size_t cap) {
    regex_t rx;
    regmatch_t m[3];
    if (compile_rule(&rx, pattern)) return -1;
    size_t pos = 0, n = 0;
    for (;;) {
        int rc = regexec(&rx, s + pos, 3, m, pos ? REG_NOTBOL : 0);
        if (rc == REG_NOMATCH) break;
        if (rc || n + 2 > cap || m[2].rm_so < 0 || m[2].rm_eo <= m[2].rm_so) {
            regfree(&rx);
            return -1;
        }
        out[n++] = pos + m[2].rm_so;
        pos += m[2].rm_eo;
        out[n++] = pos;
    }
    regfree(&rx);
    return (int32_t)n;
}
// Bounded process-thread cache of compiled rules only, never input strings.
// Keep regex_t at a fixed address. The server uses one long-lived stdio thread.
static _Thread_local struct { char *rule; regex_t rx; } rules[32];
static _Thread_local size_t cursor;
int32_t cortex_match(const char *pattern, const char *subject) {
    regex_t local, *rx = NULL;
    regmatch_t groups[2];
    for (size_t i = 0; i < 32; ++i) {
        if (rules[i].rule && !strcmp(rules[i].rule, pattern)) {
            rx = &rules[i].rx;
            break;
        }
    }
    if (!rx && strlen(pattern) <= 4096) {
        size_t i = cursor++ % 32;
        rx = &rules[i].rx;
        if (rules[i].rule) { regfree(rx); free(rules[i].rule); rules[i].rule = NULL; }
        if (compile_rule(rx, pattern)) return -1;
        rules[i].rule = strdup(pattern);
        if (!rules[i].rule) { regfree(rx); return -1; }
    }
    if (!rx) {
        rx = &local;
        if (compile_rule(rx, pattern)) return -1;
    }
    int rc = regexec(rx, subject, 2, groups, 0);
    if (rx == &local) regfree(rx);
    if (rc == REG_NOMATCH) return 0;
    if (rc) return -1;
    return 1 + (groups[1].rm_so >= 0 ? groups[1].rm_so : groups[0].rm_so);
}
