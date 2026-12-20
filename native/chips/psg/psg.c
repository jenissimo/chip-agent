#include "psg.h"

#include <string.h>

enum { PSG_DIVIDER = 16, PSG_LFSR_SEED = 0x8000 };

/* 2 dB steps, with the last code as hard silence. Full scale leaves room for
   four simultaneous channels in signed 16-bit PCM. */
static const int16_t psg_level[16] = {
    8191, 6507, 5170, 4107, 3262, 2591, 2058, 1635,
    1299, 1032, 820, 651, 517, 411, 326, 0
};

/* The Mega Drive PSG treats a written zero divisor as the fastest tone. */
static uint16_t psg_period(uint16_t value) { return value ? value : 1u; }

static uint16_t psg_noise_period(const PSGState *psg) {
    switch (psg->noise_control & 3u) {
    case 0: return 32;
    case 1: return 64;
    case 2: return 128;
    default: return (uint16_t)(psg_period(psg->tone_period[2]) << 1);
    }
}

static void psg_noise_clock(PSGState *psg) {
    uint16_t feedback = (uint16_t)(psg->noise_lfsr & 1u);
    if (psg->noise_control & 4u) feedback ^= (uint16_t)((psg->noise_lfsr >> 3) & 1u);
    psg->noise_lfsr = (uint16_t)((psg->noise_lfsr >> 1) | (feedback << 15));
    psg->noise_output = (uint8_t)(psg->noise_lfsr & 1u);
}

static void psg_tick(PSGState *psg) {
    unsigned channel;
    for (channel = 0; channel != 3; ++channel) {
        if (psg->tone_count[channel] && --psg->tone_count[channel] == 0) {
            psg->tone_count[channel] = psg_period(psg->tone_period[channel]);
            psg->tone_output[channel] ^= 1u;
        }
    }
    if (psg->noise_count && --psg->noise_count == 0) {
        psg->noise_count = psg_noise_period(psg);
        psg_noise_clock(psg);
    }
}

static int32_t psg_output(const PSGState *psg) {
    int32_t sum = 0;
    unsigned channel;
    for (channel = 0; channel != 3; ++channel) {
        int32_t level = psg_level[psg->volume[channel]];
        if (!(psg->mute_mask & ((uint64_t)1 << channel)) && psg->tone_output[channel]) sum -= level;
    }
    if (!(psg->mute_mask & 8u)) {
        int32_t level = psg_level[psg->volume[3]];
        if (psg->noise_output) sum -= level;
    }
    return sum;
}

static void psg_reset(void *state) {
    PSGState *psg = (PSGState *)state;
    memset(psg, 0, sizeof(*psg));
    psg->noise_lfsr = PSG_LFSR_SEED;
    memset(psg->volume, 15, sizeof(psg->volume));
    psg->latch = 3; /* Sega VDP powers up with tone 1 volume selected. */
    psg->divider = PSG_DIVIDER;
}

static void psg_write_data(PSGState *psg, uint8_t value) {
    unsigned channel = psg->latch >> 1;
    if (psg->latch & 1u) {
        psg->volume[channel] = value & 15u;
    } else if (channel == 3) {
        psg->noise_control = value & 7u;
        psg->noise_lfsr = PSG_LFSR_SEED;
        psg->noise_output = 0;
        psg->noise_count = psg_noise_period(psg);
    } else if (value & 0x80u) {
        psg->tone_period[channel] = (uint16_t)((psg->tone_period[channel] & 0x3f0u) | (value & 15u));
        psg->tone_count[channel] = psg_period(psg->tone_period[channel]);
        if (channel == 2 && (psg->noise_control & 3u) == 3u)
            psg->noise_count = psg_noise_period(psg);
    } else {
        psg->tone_period[channel] = (uint16_t)((psg->tone_period[channel] & 15u) | ((uint16_t)(value & 63u) << 4));
        psg->tone_count[channel] = psg_period(psg->tone_period[channel]);
        if (channel == 2 && (psg->noise_control & 3u) == 3u)
            psg->noise_count = psg_noise_period(psg);
    }
}

static void psg_write(void *state, uint16_t address, uint8_t value) {
    PSGState *psg = (PSGState *)state;
    if (address != PM_PSG_DATA_ADDRESS) return;
    if (value & 0x80u) psg->latch = (uint8_t)((value >> 4) & 7u);
    psg_write_data(psg, value);
}

static void psg_mute(void *state, uint64_t mask) { ((PSGState *)state)->mute_mask = mask & 15u; }

static void psg_step(void *state, uint32_t cycles, int32_t *left, int32_t *right) {
    PSGState *psg = (PSGState *)state;
    int64_t total = 0;
    uint32_t remaining = cycles;
    if (!cycles) {
        *left = *right = psg_output(psg);
        return;
    }
    while (remaining) {
        uint32_t span = remaining < psg->divider ? remaining : psg->divider;
        total += (int64_t)psg_output(psg) * span;
        psg->divider = (uint8_t)(psg->divider - span);
        remaining -= span;
        if (!psg->divider) {
            psg_tick(psg);
            psg->divider = PSG_DIVIDER;
        }
    }
    total /= cycles;
    *left = *right = (int32_t)total;
}

const PMChipBackend pm_psg_backend = {
    {PM_CHIP_API_VERSION, sizeof(PSGState), PM_CHIP_CAP_VOICE_MASK | PM_CHIP_CAP_REGISTER_TRACE,
     "sega-vdp-psg"},
    psg_reset, psg_write, psg_mute, psg_step
};
