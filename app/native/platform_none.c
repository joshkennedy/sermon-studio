#include "studio.h"

int32_t studio_platform_start(void) { return -1; }
void studio_platform_drain(int32_t fd) { (void)fd; }
void studio_drop_attach(void) {}
int32_t studio_drop_hovering(void) { return 0; }
int64_t studio_drop_take(uint8_t *out, size_t cap) { (void)out; (void)cap; return 0; }
void studio_icon_show(const uint8_t *rgba, size_t len, int32_t changed) { (void)rgba; (void)len; (void)changed; }
int32_t studio_prefers_dark(void) { return 0; }
int32_t studio_reduces_motion(void) { return 0; }
int32_t studio_audio_load(const uint8_t *path, size_t len) { (void)path; (void)len; return -1; }
void studio_audio_play(void) {}
void studio_audio_pause(void) {}
void studio_audio_seek(int64_t ms) { (void)ms; }
int64_t studio_audio_position(void) { return 0; }
int32_t studio_audio_playing(void) { return 0; }
int64_t studio_resources(uint8_t *out, size_t cap) { (void)out; (void)cap; return 0; }
