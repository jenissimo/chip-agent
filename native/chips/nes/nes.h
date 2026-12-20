/* NTSC Ricoh 2A03 APU. The caller owns state and optional DPCM ROM. */
#ifndef PROC_MUSIC_NES_H
#define PROC_MUSIC_NES_H

#include "../pm_chip.h"
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

enum { PM_NES_CLOCK_MILLIHZ = 1789773000u, PM_NES_DPCM_BASE = 0x8000 };

typedef struct NESPulse {
  uint16_t timer, count;
  uint8_t duty, phase, length, envelope, env_divider, env_start;
  uint8_t loop, constant, volume, sweep, sweep_period, sweep_divider;
  uint8_t sweep_negate, sweep_shift, sweep_reload, enabled;
} NESPulse;

typedef struct NESTriangle {
  uint16_t timer, count;
  uint8_t phase, length, linear, linear_reload, linear_control;
  uint8_t linear_reload_flag, enabled;
} NESTriangle;

typedef struct NESNoise {
  uint16_t count, shift;
  uint8_t period, length, envelope, env_divider, env_start;
  uint8_t loop, constant, volume, mode, enabled;
} NESNoise;

typedef struct NESDMC {
  uint16_t period, count, address, bytes;
  uint8_t control, output, shift, bits, sample, sample_full;
  uint8_t enabled, irq, silence;
} NESDMC;

typedef struct NESState {
  NESPulse pulse[2];
  NESTriangle triangle;
  NESNoise noise;
  NESDMC dmc;
  const uint8_t *memory;
  size_t memory_size;
  uint64_t mute_mask;
  uint32_t frame_cycle;
  /* Tables avoid division in the CPU-cycle hot path. dc is Q16. */
  int16_t pulse_mix[31], tnd_mix[203];
  int64_t dc;
  uint8_t dmc_address, dmc_length;
  uint8_t frame_mode, frame_irq, frame_irq_inhibit;
} NESState;

extern const PMChipBackend pm_nes_backend;
/* Set only while stopped. ROM maps to CPU $8000..$FFFF and is capped at 32 KiB.
 */
void pm_nes_memory(NESState *nes, const uint8_t *data, size_t size);
uint8_t pm_nes_status(NESState *nes);

#ifdef __cplusplus
}
#endif
#endif
