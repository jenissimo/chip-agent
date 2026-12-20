/* Digital portion of the MOS 6581/8580 SID model. */
#ifndef PROC_MUSIC_SID_H
#define PROC_MUSIC_SID_H

#include <stdint.h>

#include "../pm_chip.h"
#include "sid_filter.h"

#ifdef __cplusplus
extern "C" {
#endif

enum { PM_SID_6581 = 6581, PM_SID_8580 = 8580 };

typedef struct PMSidVoice {
    uint32_t phase;       /* 24-bit phase accumulator. */
    uint32_t noise;       /* 23-bit LFSR, never zero in normal operation. */
    uint16_t rate_count;
    uint8_t env;
    uint8_t exp_count;
    uint8_t state;        /* 0 attack, 1 decay/sustain, 2 release. */
    uint8_t gate;
} PMSidVoice;

typedef struct SidState {
    uint8_t regs[25];
    PMSidVoice voice[3];
    SidFilter filter;
    uint64_t mute_mask;
    uint32_t clock_millihz;
    int32_t last;
    unsigned model;
} SidState;

extern const PMChipBackend pm_sid_backend;

/* Call after pm_chip_bus_init or a bus reset. It establishes the analogue
   revision and its oscillator clock. Invalid arguments select 6581 PAL. */
void pm_sid_configure(SidState *sid, unsigned model, uint32_t clock_millihz);
uint8_t pm_sid_read(const SidState *sid, uint16_t address);

#ifdef __cplusplus
}
#endif
#endif
