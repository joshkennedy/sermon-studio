#include "studio.h"

#include <time.h>

int32_t studio_worker_start(const uint8_t *argv, size_t argv_len) { (void)argv; (void)argv_len; return -1; }
int64_t studio_worker_read(int32_t fd, uint8_t *out, size_t cap) { (void)fd; (void)out; (void)cap; return -1; }
int32_t studio_worker_write(int32_t fd, const uint8_t *data, size_t len) { (void)fd; (void)data; (void)len; return -1; }
void studio_worker_stop(int32_t fd) { (void)fd; }

int64_t studio_today(void) {
    time_t now = time(NULL);
    struct tm here;
    localtime_s(&here, &now);
    int64_t y = here.tm_year + 1900, m = here.tm_mon + 1, d = here.tm_mday;
    y -= m <= 2;
    int64_t yoe = y % 400, doy = (153 * (m > 2 ? m - 3 : m + 9) + 2) / 5 + d - 1;
    return y / 400 * 146097 + yoe * 365 + yoe / 4 - yoe / 100 + doy - 719468;
}
