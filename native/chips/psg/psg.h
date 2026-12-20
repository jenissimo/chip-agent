/* Sega VDP PSG (SN76489-compatible) backend for PMChipBus. */
#ifndef PROC_MUSIC_PSG_H
#define PROC_MUSIC_PSG_H

#include <stdint.h>

#include "../pm_chip.h"

#ifdef __cplusplus
extern "C" {
#endif

enum { PM_PSG_DATA_ADDRESS = 0x200 };

/* All counters are in PSG clock ticks. The host supplies master_clock / 15. */
typedef struct PSGState {
    uint16_t tone_period[3];
    uint16_t tone_count[3];
    uint16_t noise_count;
    uint16_t noise_lfsr;
    uint8_t volume[4];
    uint8_t tone_output[3];
    uint8_t noise_output;
    uint8_t noise_control;
    uint8_t latch;
    uint8_t divider;
    uint64_t mute_mask;
} PSGState;

extern const PMChipBackend pm_psg_backend;

#ifdef __cplusplus
}
#endif
#endif
