#include "gbm_playdate.h"
#include <string.h>

void gbm_playdate_init(GbmPlaydate *p, GbmQuality quality) {
    p->quality = quality;
    p->pending = p->available = p->sounding = 0;
    memset(p->history, 0, sizeof(p->history));
    chip_init(&p->chip, quality == GBM_ECO ? 22050 : 44100);
}

/* Cubic midpoint. Delay by two input samples to avoid reading ahead. */
static void expand(int16_t h[4], const int16_t *src, int16_t *dst, int n) {
    int a = h[0], b = h[1], c = h[2], mid = 0;
#if defined(__GNUC__) && !defined(__clang__)
#pragma GCC unroll 4
#endif
    for (int i = 0; i < n; i += 2) {
        int d = src[i/2];
        mid = (9*(b+c) - a - d + 8) >> 4;
#if defined(__ARM_FEATURE_SAT) && defined(__GNUC__) && !defined(__clang__)
        mid = __builtin_arm_ssat(mid, 16);
#else
        if (mid > 32767) mid = 32767;
        if (mid < -32768) mid = -32768;
#endif
        dst[i] = b;
        if (i+1 < n) dst[i+1] = mid;
        a = b; b = c; c = d;
    }
    h[0] = a; h[1] = b; h[2] = c; h[3] = mid;
}

int gbm_playdate_render(void *ctx, int16_t *l, int16_t *r, int n) {
    GbmPlaydate *p = ctx;
    if (!l || !r || n <= 0) return 0;
    if (p->quality != GBM_ECO) return chip_render(&p->chip, l, r, n);
    int active = p->pending;
    if (p->pending) {
        *l++ = p->history[0][3];
        *r++ = p->history[1][3];
        p->pending = 0;
        --n;
    }
    /* One render supplies two standard callbacks. Only refill on demand. */
    while (n) {
        if (!p->available) {
            p->sounding = chip_render(&p->chip, p->buffer[0], p->buffer[1], 256);
            if (!p->sounding) {
                /* Drain the interpolation tail without queuing idle audio. */
                for (int ch = 0; ch < 2; ++ch)
                    for (int i = 0; i < 3; ++i) active |= p->history[ch][i] != 0;
                memset(p->buffer, 0, sizeof(p->buffer));
            }
            p->available = 256;
        }
        int k = n < 2*p->available ? n : 2*p->available;
        int offset = 256 - p->available;
        expand(p->history[0], p->buffer[0]+offset, l, k);
        expand(p->history[1], p->buffer[1]+offset, r, k);
        active |= p->sounding;
        p->available -= (k+1)/2;
        if (!p->sounding) p->available = 0;
        p->pending = k & 1;
        n -= k; l += k; r += k;
    }
    return active;
}
