#include "sid_filter.h"

enum { SID_6581 = 6581, SID_8580 = 8580, SID_FRACTION = 256,
       SID_INTERNAL_LIMIT = 1048576 * SID_FRACTION };

static int32_t sid_clamp(int32_t value, int32_t low, int32_t high) {
    return value < low ? low : value > high ? high : value;
}

static int32_t sid_q16_mul(int32_t left, int32_t right) {
    return (int32_t)(((int64_t)left * right) / 65536);
}

/* Rate conversion belongs on a register write, never in tick(). */
static void sid_filter_update(SidFilter *filter) {
    uint32_t raw = filter->cutoff;
    uint32_t hz;
    uint64_t numerator;
    if (filter->model == SID_8580) hz = 30u + raw * 12470u / 2047u;
    else hz = 30u + (uint32_t)((uint64_t)raw * raw * 12470u /
                                (2047u * 2047u));
    numerator = (uint64_t)hz * 411775000u;
    filter->coefficient = (uint16_t)(numerator / filter->clock_millihz);
    if (filter->coefficient > 6144u) filter->coefficient = 6144u;
}

void sid_filter_init(SidFilter *filter, unsigned model, uint32_t clock_millihz) {
    if (!filter) return;
    filter->lp = 0;
    filter->bp = 0;
    filter->clock_millihz = clock_millihz ? clock_millihz : 985248401u;
    filter->cutoff = 0;
    filter->coefficient = 0;
    filter->resonance = 0;
    filter->route = 0;
    filter->mode = 0;
    filter->volume = 0;
    filter->model = model == SID_8580 ? SID_8580 : SID_6581;
    sid_filter_update(filter);
}

void sid_filter_write(SidFilter *filter, uint16_t address, uint8_t value) {
    if (!filter) return;
    switch (address) {
    case 21:
        filter->cutoff = (uint16_t)((filter->cutoff & 0x7f8u) | (value & 7u));
        sid_filter_update(filter);
        break;
    case 22:
        filter->cutoff = (uint16_t)((filter->cutoff & 7u) | ((uint16_t)value << 3));
        sid_filter_update(filter);
        break;
    case 23:
        filter->resonance = (uint8_t)(value >> 4);
        filter->route = (uint8_t)(value & 15u);
        break;
    case 24:
        filter->mode = (uint8_t)(value & 0xf0u);
        filter->volume = (uint8_t)(value & 15u);
        break;
    default:
        break;
    }
}

int32_t sid_filter_tick(SidFilter *filter, int32_t a, int32_t b, int32_t c) {
    int32_t voices[3];
    int32_t direct = 0, input = 0, hp, filtered = 0;
    int32_t damping;
    unsigned i;
    if (!filter) return 0;
    voices[0] = sid_clamp(a, -32768, 32767);
    voices[1] = sid_clamp(b, -32768, 32767);
    voices[2] = sid_clamp(c, -32768, 32767);
    for (i = 0; i != 3; ++i) {
        if (filter->route & (1u << i)) input += voices[i] * SID_FRACTION;
        else if (i != 2 || !(filter->mode & 0x80u)) direct += voices[i];
    }
    damping = 65536 - (int32_t)filter->resonance * 3328;
    hp = input - filter->lp - sid_q16_mul(damping, filter->bp);
    hp = sid_clamp(hp, -SID_INTERNAL_LIMIT, SID_INTERNAL_LIMIT);
    filter->bp += sid_q16_mul(filter->coefficient, hp);
    filter->bp = sid_clamp(filter->bp, -SID_INTERNAL_LIMIT, SID_INTERNAL_LIMIT);
    filter->lp += sid_q16_mul(filter->coefficient, filter->bp);
    filter->lp = sid_clamp(filter->lp, -SID_INTERNAL_LIMIT, SID_INTERNAL_LIMIT);
    if (filter->mode & 0x10u) filtered += filter->lp / SID_FRACTION;
    if (filter->mode & 0x20u) filtered += filter->bp / SID_FRACTION;
    if (filter->mode & 0x40u) filtered += hp / SID_FRACTION;
    return sid_clamp((direct + filtered) * filter->volume / 45,
                     -32768, 32767);
}
