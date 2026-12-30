// The few things Blood's ui package does not cover yet: files dropped on the
// window, audio playback, the system appearance, and a worker process whose
// output can wake the window. Every platform implements this one header.
#pragma once
#include <stddef.h>
#include <stdint.h>

// Worker: one child process that speaks JSON lines over a private socket.
// `argv` is NUL separated. Returns a descriptor that is readable when a reply
// is waiting, or a negative errno.
int32_t studio_worker_start(const uint8_t *argv, size_t argv_len);
// Bytes read, 0 when nothing is waiting, -1 when the worker has gone.
int64_t studio_worker_read(int32_t fd, uint8_t *out, size_t cap);
int32_t studio_worker_write(int32_t fd, const uint8_t *data, size_t len);
void studio_worker_stop(int32_t fd);

// Platform events. The descriptor becomes readable after a drop, a drag
// entering or leaving, a change of appearance, or the end of playback.
int32_t studio_platform_start(void);
// Call when the descriptor wakes. Attaches the drop target when a window appears.
void studio_platform_drain(int32_t fd);
void studio_drop_attach(void);
int32_t studio_drop_hovering(void);
// Copies the dropped path or link and clears it. Returns its length.
int64_t studio_drop_take(uint8_t *out, size_t cap);
// Gives the app the icon drawn in this square of straight RGBA cells, or its own when empty.
// `changed` is 0 when the app has only just started and the choice is an old one.
void studio_icon_show(const uint8_t *rgba, size_t len, int32_t changed);
int32_t studio_prefers_dark(void);
int32_t studio_reduces_motion(void);

// Playback. Times are milliseconds.
int32_t studio_audio_load(const uint8_t *path, size_t len);
void studio_audio_play(void);
void studio_audio_pause(void);
void studio_audio_seek(int64_t ms);
int64_t studio_audio_position(void);
int32_t studio_audio_playing(void);
// Today's date here, as days since 1970-01-01.
int64_t studio_today(void);
// The folder with the bundled worker. Empty outside an app bundle.
int64_t studio_resources(uint8_t *out, size_t cap);
