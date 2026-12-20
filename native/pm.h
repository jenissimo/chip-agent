/* ChipAgent PM01 runtime. See docs/SPEC.md for the bytecode contract. */
#ifndef PROC_MUSIC_PM_H
#define PROC_MUSIC_PM_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define PM_MAX_MUSIC_VOICES 8u
#define PM_MAX_SFX 32u
#define PM_MAX_PATCHES 32u
#define PM_SFX_SLOTS 2u
#define PM_MASK_MUSIC 0x00ffu
#define PM_MASK_SFX 0x0100u
#define PM_MASK_ALL (PM_MASK_MUSIC | PM_MASK_SFX)

typedef struct PMVoice {
    uint32_t phase;
    uint32_t increment;
    uint32_t noise;
    int32_t gain;
    int32_t target;
    uint8_t wave;
    uint8_t active;
#ifndef PM_NO_PATCHES
    const uint8_t *patch;
    uint64_t patch_time;
    uint8_t patch_step;
    uint8_t patch_ticks;
    uint8_t patch_note;
    uint8_t patch_level;
    uint8_t patch_releasing;
#endif
} PMVoice;

typedef struct PMSfxSlot {
    PMVoice voice;
    PMVoice tail;
    uint64_t time;
    uint8_t def;
    uint8_t row;
    uint8_t active;
} PMSfxSlot;

/*
 * The runtime owns no resource memory. `blob` must remain readable for PM's
 * lifetime. Its state is deliberately public so small hosts can store it
 * statically. Never mutate fields directly while pm_render is running.
 */
typedef struct PM {
    const uint8_t *blob;
    const uint8_t *patterns;
    uint64_t music_time;
    uint64_t music_denominator;
    uint32_t sample_rate;
    uint32_t rng;
    uint16_t bpm;
    uint8_t rows_per_pattern;
    uint8_t voice_count;
    uint8_t order_length;
    uint8_t order;
    uint8_t row;
    uint8_t pattern;
    uint8_t started;
    uint16_t output_mask;
    int32_t music_gain;
    int32_t music_target;
    PMVoice music[PM_MAX_MUSIC_VOICES];
    const uint8_t *sfx[PM_MAX_SFX];
    PMSfxSlot sfx_slots[PM_SFX_SLOTS];
    uint8_t sfx_count;
#ifndef PM_NO_PATCHES
    /* The patch area is at most 8320 bytes, even for >64 KiB songs. */
    const uint8_t *patch_area;
    uint16_t patch_offsets[PM_MAX_PATCHES];
    uint8_t patch_count;
#endif
} PM;

size_t pm_size(void);
int pm_init(PM *pm, const uint8_t *blob, size_t blob_size,
            uint32_t sample_rate, uint32_t seed);
void pm_render(PM *pm, int16_t *interleaved_stereo, uint32_t frames);
int pm_sfx(PM *pm, const char *name);
/* Cache indices only for the lifetime of the loaded bank. */
int pm_sfx_find(const PM *pm, const char *name);
int pm_sfx_index(PM *pm, unsigned index);
void pm_music(PM *pm, int enabled);
void pm_stop_sfx(PM *pm);
/* Restart a validated resource, without rescanning its cells. */
void pm_restart(PM *pm, uint32_t seed);
/* Bits 0-7 expose music voices, bit 8 exposes the shared SFX bus. Playback
   state advances identically while a voice or the SFX bus is hidden. */
void pm_mask(PM *pm, uint16_t mask);

#ifdef __cplusplus
}
#endif
#endif
