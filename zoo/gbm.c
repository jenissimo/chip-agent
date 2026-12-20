#include <stddef.h>
#include "chip.h"

static Chip chip;
uint8_t blob[65536];
static int16_t pcm[1470];

void *memset(void *dst, int val, size_t n) {
    uint8_t *p = dst;
    while (n--) *p++ = val;
    return dst;
}

void *memcpy(void *dst, const void *src, size_t n) {
    uint8_t *p = dst;
    const uint8_t *s = src;
    while (n--) *p++ = *s++;
    return dst;
}

void load_song(unsigned mute) {
    chip_init(&chip, 44100);
    chip_post(&chip, CHIP_PLAY, 0, 0, blob);
    if (mute) chip_post(&chip, CHIP_MUTE, mute, 0, NULL);
}

int16_t *render_block(void) {
    if (!chip_render(&chip, pcm, pcm+735, 735)) memset(pcm, 0, sizeof pcm);
    return pcm;
}
