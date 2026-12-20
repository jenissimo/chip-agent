/* Single-owner audio worklet. Command ids follow the order in game.json. */
#include "scene.h"
#include <string.h>

void *memcpy(void *dst, const void *src, size_t n) {
    uint8_t *p = dst;
    const uint8_t *q = src;
    while (n--) *p++ = *q++;
    return dst;
}

static PMDirector d;
static PMEffects f;
static int16_t pcm[2048];
#include "fortress.h"

int command(unsigned op, int value) {
    if (op <= 1) return pm_dir_set(&d, op, value);
    if (op == 5) return pm_fx_stop(&f, 1);
    if (op >= 2 && op <= 4) return pm_fx_play(&f, op-2, 90, value);
    return 0;
}

unsigned section(void) { return pm_dir_section(&d); }

int16_t *render(unsigned frames) {
    if (frames > 1024) return NULL;
    pm_scene_render(&d, &f, pcm, frames);
    return pcm;
}
