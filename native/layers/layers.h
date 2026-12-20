/* Deterministic layered SFX host. Resources are caller-owned. */
#ifndef PROC_MUSIC_LAYERS_H
#define PROC_MUSIC_LAYERS_H

#include "../pm.h"
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

enum {
    PM_FX_DEFINITIONS = 16,
    PM_FX_LAYERS = 4,
    PM_FX_INSTANCES = 8
};

typedef struct PMFXLayer {
    uint32_t delay;
    uint8_t index;
    uint8_t gain;
    int8_t pan;
} PMFXLayer;

typedef struct PMFXDefinition {
    uint64_t last_play;
    uint32_t cooldown;
    uint32_t period;
    uint8_t priority;
    uint8_t limit;
    uint8_t layer_count;
    PMFXLayer layer[PM_FX_LAYERS];
} PMFXDefinition;

typedef struct PMFXInstance {
    uint64_t due;
    uint64_t ordinal;
    uint8_t definition;
    uint8_t layer;
    uint8_t state;
    uint8_t gain;
    int8_t pan;
} PMFXInstance;

typedef struct PMEffects {
    const uint8_t *blob;
    size_t blob_bytes;
    uint64_t frame;
    uint64_t ordinal;
    uint32_t rate;
    uint32_t seed;
    uint16_t mask;
    uint8_t count;
    uint8_t configured;
    PMFXDefinition definition[PM_FX_DEFINITIONS];
    PMFXInstance instance[PM_FX_INSTANCES];
    PM player[PM_FX_INSTANCES];
} PMEffects;

size_t pm_fx_size(void);
int pm_fx_init(PMEffects *d, const uint8_t *blob, size_t bytes,
               uint32_t rate, uint32_t seed);
int pm_fx_add(PMEffects *d, uint32_t priority, uint32_t cooldown,
              uint32_t limit, uint32_t period);
int pm_fx_layer(PMEffects *d, uint32_t id, const char *sfx,
                uint32_t delay, uint32_t gain, int32_t pan);
int pm_fx_start(PMEffects *d);
int pm_fx_play(PMEffects *d, uint32_t id, uint32_t gain, int32_t pan);
int pm_fx_stop(PMEffects *d, uint32_t id);
void pm_fx_mask(PMEffects *d, uint32_t mask);
uint64_t pm_fx_frame(const PMEffects *d);
void pm_fx_render(PMEffects *d, int16_t *stereo, uint32_t frames);
size_t pm_fx_save(const PMEffects *d, uint8_t *out, size_t cap);
int pm_fx_load(PMEffects *d, const uint8_t *in, size_t bytes);

#ifdef __cplusplus
}
#endif
#endif
