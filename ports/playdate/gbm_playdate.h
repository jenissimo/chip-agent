#ifndef GBM_PLAYDATE_H
#define GBM_PLAYDATE_H
#include "chip.h"

typedef enum { GBM_FULL, GBM_ECO } GbmQuality;
typedef struct {
    Chip chip;
    GbmQuality quality;
    int pending, available, sounding;
    int16_t buffer[2][256];
    int16_t history[2][4];
} GbmPlaydate;

void gbm_playdate_init(GbmPlaydate *p, GbmQuality quality);
/* Stereo addSource callback. Post music and SFX through &p->chip. */
int gbm_playdate_render(void *ctx, int16_t *left, int16_t *right, int n);
#endif
