/* Fixed-memory PM01 bridge for WebAssembly. No allocator and no imports. */
#include <stddef.h>
#include <stdint.h>

#include "../native/pm.h"

/* Largest PM01 plus PM02's 32 instruments of 64 four-byte steps. */
enum { PMW_BLOB_CAPACITY = 74476 + 32 * (4 + 64 * 4), PMW_FRAMES = 4096 };

/* pm.c deliberately needs only this small subset of the C string API. */
void *memset(void *dst, int value, size_t count) {
    uint8_t *out = dst;
    while (count--) *out++ = (uint8_t)value;
    return dst;
}
int memcmp(const void *left, const void *right, size_t count) {
    const uint8_t *a = left, *b = right;
    while (count--) if (*a++ != *b++) return a[-1] < b[-1] ? -1 : 1;
    return 0;
}
int strcmp(const char *left, const char *right) {
    while (*left && *left == *right) { ++left; ++right; }
    return (uint8_t)*left - (uint8_t)*right;
}

static PM pmw_player;
static uint8_t pmw_blob[PMW_BLOB_CAPACITY];
static int16_t pmw_pcm[PMW_FRAMES * 2];
static char pmw_name[16];
static uint8_t pmw_loaded;

__attribute__((export_name("pmw_blob_ptr")))
uint32_t pmw_blob_ptr(void) { return (uint32_t)(uintptr_t)pmw_blob; }
__attribute__((export_name("pmw_blob_capacity")))
uint32_t pmw_blob_capacity(void) { return PMW_BLOB_CAPACITY; }
__attribute__((export_name("pmw_pcm_ptr")))
uint32_t pmw_pcm_ptr(void) { return (uint32_t)(uintptr_t)pmw_pcm; }
__attribute__((export_name("pmw_frame_capacity")))
uint32_t pmw_frame_capacity(void) { return PMW_FRAMES; }
__attribute__((export_name("pmw_name_ptr")))
uint32_t pmw_name_ptr(void) { return (uint32_t)(uintptr_t)pmw_name; }

__attribute__((export_name("pmw_load")))
uint32_t pmw_load(uint32_t length, uint32_t rate, uint32_t seed) {
    pmw_loaded = 0;
    if (length > PMW_BLOB_CAPACITY) return 0;
    pmw_loaded = pm_init(&pmw_player, pmw_blob, length, rate, seed) ? 1 : 0;
    return pmw_loaded;
}
__attribute__((export_name("pmw_render")))
uint32_t pmw_render(uint32_t frames) {
    if (!pmw_loaded || frames > PMW_FRAMES) return 0;
    pm_render(&pmw_player, pmw_pcm, frames);
    return 1;
}
__attribute__((export_name("pmw_sfx")))
uint32_t pmw_sfx(uint32_t length) {
    if (!pmw_loaded || !length || length > 15) return 0;
    pmw_name[length] = 0;
    return pm_sfx(&pmw_player, pmw_name) ? 1 : 0;
}
__attribute__((export_name("pmw_mask")))
void pmw_mask(uint32_t mask) { pm_mask(&pmw_player, (uint16_t)mask); }
__attribute__((export_name("pmw_music")))
void pmw_music(uint32_t enabled) { pm_music(&pmw_player, enabled != 0); }
