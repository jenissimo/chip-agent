/* Integer, one-clock SID filter. It has no ownership outside SidFilter. */
#ifndef PROC_MUSIC_SID_FILTER_H
#define PROC_MUSIC_SID_FILTER_H

#include <stdint.h>

typedef struct SidFilter {
    int32_t lp;
    int32_t bp;
    uint32_t clock_millihz;
    uint16_t cutoff;
    uint16_t coefficient;
    uint8_t resonance;
    uint8_t route;
    uint8_t mode;
    uint8_t volume;
    uint16_t model; /* PM_SID_6581 or PM_SID_8580 from sid.h. */
} SidFilter;

void sid_filter_init(SidFilter *filter, unsigned model, uint32_t clock_millihz);
void sid_filter_write(SidFilter *filter, uint16_t address, uint8_t value);
int32_t sid_filter_tick(SidFilter *filter, int32_t a, int32_t b, int32_t c);

#endif
