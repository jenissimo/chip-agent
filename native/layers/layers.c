#include "layers.h"

#include "../pm_state.h"

#include <limits.h>
#include <string.h>

enum { FX_FREE, FX_WAITING, FX_PLAYING, FX_STOPPING };

static uint32_t fx_seed(const PMEffects *fx, unsigned slot) {
    return fx->seed ^ (uint32_t)(slot * 0x9e3779b9u) ^ (uint32_t)fx->instance[slot].ordinal;
}

static void fx_restart(PMEffects *fx, unsigned slot) {
    pm_restart(&fx->player[slot], fx_seed(fx, slot));
    pm_music(&fx->player[slot], 0);
    pm_mask(&fx->player[slot], PM_MASK_SFX);
}

static int fx_idle(const PM *pm) {
    unsigned i;
    for (i = 0; i < PM_SFX_SLOTS; ++i) {
        const PMSfxSlot *slot = &pm->sfx_slots[i];
        if (slot->active || slot->voice.gain || slot->tail.gain) return 0;
#ifndef PM_NO_PATCHES
        if (slot->voice.patch || slot->tail.patch) return 0;
#endif
    }
    return 1;
}

static void fx_free(PMEffects *fx, unsigned slot) {
    memset(&fx->instance[slot], 0, sizeof(fx->instance[slot]));
    /* An idle player has no audible state, so make its snapshot independent
       from the size of the block in which its final release was rendered. */
    fx_restart(fx, slot);
}

static unsigned fx_count(const PMEffects *fx, unsigned id) {
    unsigned i, j, result = 0;
    for (i = 0; i < PM_FX_INSTANCES; ++i) {
        const PMFXInstance *instance = &fx->instance[i];
        if (!instance->state || instance->definition != id) continue;
        for (j = 0; j < i; ++j)
            if (fx->instance[j].state && fx->instance[j].definition == id &&
                fx->instance[j].ordinal == instance->ordinal) break;
        if (j == i) ++result;
    }
    return result;
}

static int fx_lower(const PMEffects *fx, unsigned slot, unsigned id) {
    const PMFXInstance *instance = &fx->instance[slot];
    return instance->state && fx->definition[instance->definition].priority < fx->definition[id].priority;
}

static int fx_older_lower(const PMEffects *fx, unsigned a, unsigned b) {
    const PMFXInstance *left = &fx->instance[a], *right = &fx->instance[b];
    uint8_t lp = fx->definition[left->definition].priority;
    uint8_t rp = fx->definition[right->definition].priority;
    return lp < rp || (lp == rp && left->ordinal < right->ordinal);
}

static void fx_launch(PMEffects *fx, unsigned slot) {
    PMFXInstance *instance = &fx->instance[slot];
    PMFXDefinition *definition = &fx->definition[instance->definition];
    PMFXLayer *layer = &definition->layer[instance->layer];
    fx_restart(fx, slot);
    if (!pm_sfx_index(&fx->player[slot], layer->index)) { fx_free(fx, slot); return; }
    instance->state = FX_PLAYING;
    instance->due = definition->period ? fx->frame + definition->period : 0;
}

static void fx_due(PMEffects *fx) {
    unsigned i;
    for (i = 0; i < PM_FX_INSTANCES; ++i) {
        PMFXInstance *instance = &fx->instance[i];
        if (instance->state == FX_WAITING && instance->due <= fx->frame) fx_launch(fx, i);
        else if (instance->state == FX_PLAYING && instance->due && instance->due <= fx->frame) fx_launch(fx, i);
    }
}

static void fx_reap(PMEffects *fx) {
    unsigned i;
    for (i = 0; i < PM_FX_INSTANCES; ++i) {
        PMFXInstance *instance = &fx->instance[i];
        if ((instance->state == FX_STOPPING ||
             (instance->state == FX_PLAYING && !fx->definition[instance->definition].period)) &&
            fx_idle(&fx->player[i])) fx_free(fx, i);
    }
}

size_t pm_fx_size(void) { return sizeof(PMEffects); }

int pm_fx_init(PMEffects *fx, const uint8_t *blob, size_t bytes, uint32_t rate, uint32_t seed) {
    unsigned i;
    PM prepared;
    if (!fx || !blob || !bytes || !rate || !pm_init(&prepared, blob, bytes, rate, seed)) return 0;
    memset(fx, 0, sizeof(*fx));
    fx->blob = blob; fx->blob_bytes = bytes; fx->rate = rate; fx->seed = seed; fx->mask = UINT16_MAX;
    fx->player[0] = prepared;
    for (i = 0; i < PM_FX_DEFINITIONS; ++i) fx->definition[i].last_play = UINT64_MAX;
    pm_music(&fx->player[0], 0); pm_mask(&fx->player[0], PM_MASK_SFX);
    for (i = 1; i < PM_FX_INSTANCES; ++i) fx->player[i] = fx->player[0];
    return 1;
}

int pm_fx_add(PMEffects *fx, uint32_t priority, uint32_t cooldown, uint32_t limit, uint32_t period) {
    PMFXDefinition *definition;
    if (!fx || fx->configured || fx->count == PM_FX_DEFINITIONS || priority > 255 || !limit || limit > PM_FX_INSTANCES) return 0;
    definition = &fx->definition[fx->count++];
    definition->priority = (uint8_t)priority; definition->cooldown = cooldown;
    definition->limit = (uint8_t)limit; definition->period = period; definition->last_play = UINT64_MAX;
    return 1;
}

int pm_fx_layer(PMEffects *fx, uint32_t id, const char *sfx, uint32_t delay, uint32_t gain, int32_t pan) {
    PMFXDefinition *definition;
    int found;
    if (!fx || fx->configured || id >= fx->count || gain > 100 || pan < -100 || pan > 100 || (found = pm_sfx_find(&fx->player[0], sfx)) < 0) return 0;
    definition = &fx->definition[id];
    if (definition->layer_count == PM_FX_LAYERS) return 0;
    definition->layer[definition->layer_count].index = (uint8_t)found;
    definition->layer[definition->layer_count].delay = delay;
    definition->layer[definition->layer_count].gain = (uint8_t)gain;
    definition->layer[definition->layer_count++].pan = (int8_t)pan;
    return 1;
}

int pm_fx_start(PMEffects *fx) {
    unsigned i;
    if (!fx || fx->configured || !fx->count) return 0;
    for (i = 0; i < fx->count; ++i) if (!fx->definition[i].layer_count) return 0;
    fx->configured = 1;
    return 1;
}

int pm_fx_play(PMEffects *fx, uint32_t id, uint32_t gain, int32_t pan) {
    PMFXDefinition *definition;
    unsigned chosen[PM_FX_INSTANCES], victim_slots[PM_FX_INSTANCES];
    unsigned count = 0, victim_slot_count = 0, i;
    uint64_t victims[PM_FX_INSTANCES];
    unsigned victim_count = 0;
    uint64_t ordinal;
    if (!fx || !fx->configured || id >= fx->count || gain > 100 || pan < -100 || pan > 100) return 0;
    definition = &fx->definition[id];
    if ((definition->last_play != UINT64_MAX && fx->frame - definition->last_play < definition->cooldown) ||
        fx_count(fx, id) >= definition->limit) return 0;
    for (i = 0; i < PM_FX_INSTANCES; ++i)
        if (!fx->instance[i].state && count < definition->layer_count) chosen[count++] = i;
    while (count < definition->layer_count) {
        unsigned victim = PM_FX_INSTANCES, victim_start, j;
        for (i = 0; i < PM_FX_INSTANCES; ++i) {
            const PMFXInstance *instance = &fx->instance[i];
            if (!fx_lower(fx, i, id)) continue;
            for (j = 0; j < victim_count && victims[j] != instance->ordinal; ++j) { }
            if (j == victim_count && (victim == PM_FX_INSTANCES || fx_older_lower(fx, i, victim))) victim = i;
        }
        if (victim == PM_FX_INSTANCES) return 0;
        victims[victim_count++] = fx->instance[victim].ordinal;
        victim_start = victim_slot_count;
        for (i = 0; i < PM_FX_INSTANCES; ++i)
            if (fx->instance[i].state && fx->instance[i].ordinal == fx->instance[victim].ordinal)
                victim_slots[victim_slot_count++] = i;
        for (i = victim_start; i < victim_slot_count && count < definition->layer_count; ++i)
            chosen[count++] = victim_slots[i];
    }
    /* All capacity checks preceded this point. A victim is removed as a whole
       event, including delayed layers, so pre-emption is atomic. */
    for (i = 0; i < victim_slot_count; ++i) fx_free(fx, victim_slots[i]);
    ordinal = ++fx->ordinal;
    for (i = 0; i < definition->layer_count; ++i) {
        PMFXInstance *instance = &fx->instance[chosen[i]];
        PMFXLayer *layer = &definition->layer[i];
        memset(instance, 0, sizeof(*instance));
        instance->definition = (uint8_t)id; instance->layer = (uint8_t)i; instance->state = FX_WAITING;
        instance->due = fx->frame + layer->delay; instance->ordinal = ordinal;
        instance->gain = (uint8_t)((gain * layer->gain + 50u) / 100u);
        instance->pan = (int8_t)(pan + layer->pan < -100 ? -100 : pan + layer->pan > 100 ? 100 : pan + layer->pan);
    }
    definition->last_play = fx->frame;
    return 1;
}

int pm_fx_stop(PMEffects *fx, uint32_t id) {
    unsigned i; int result = 0;
    if (!fx || !fx->configured || id >= fx->count) return 0;
    for (i = 0; i < PM_FX_INSTANCES; ++i) {
        PMFXInstance *instance = &fx->instance[i];
        if (!instance->state || instance->definition != id) continue;
        result = 1;
        if (instance->state == FX_WAITING) fx_free(fx, i);
        else { pm_stop_sfx(&fx->player[i]); instance->state = FX_STOPPING; }
    }
    return result;
}

void pm_fx_mask(PMEffects *fx, uint32_t mask) { if (fx) fx->mask = (uint16_t)mask; }
uint64_t pm_fx_frame(const PMEffects *fx) { return fx ? fx->frame : 0; }

static int32_t fx_scale(int32_t sample, unsigned gain, int pan, int right) {
    unsigned side = (unsigned)(right ? 100 + pan : 100 - pan);
    return (int32_t)(((int64_t)sample * gain * side) / 10000);
}

void pm_fx_render(PMEffects *fx, int16_t *out, uint32_t frames) {
    int16_t scratch[256];
    uint32_t remaining = frames, at = 0;
    if (!out) return;
    if (!fx || !fx->configured) {
        memset(out, 0, (size_t)frames * 2 * sizeof(*out));
        return;
    }
    while (remaining) {
        uint32_t chunk = remaining > 128 ? 128 : remaining;
        uint64_t next = UINT64_MAX;
        unsigned i;
        fx_due(fx);
        for (i = 0; i < PM_FX_INSTANCES; ++i) {
            PMFXInstance *instance = &fx->instance[i];
            if ((instance->state == FX_WAITING || instance->state == FX_PLAYING) && instance->due &&
                instance->due > fx->frame && instance->due < next) next = instance->due;
        }
        if (next != UINT64_MAX && next - fx->frame < chunk) chunk = (uint32_t)(next - fx->frame);
        if (!chunk) continue;
        memset(out + at * 2, 0, (size_t)chunk * 2 * sizeof(*out));
        for (i = 0; i < PM_FX_INSTANCES; ++i) {
            PMFXInstance *instance = &fx->instance[i];
            uint32_t frame;
            if (instance->state != FX_PLAYING && instance->state != FX_STOPPING) continue;
            pm_render(&fx->player[i], scratch, chunk);
            if (!(fx->mask & (uint16_t)(1u << instance->definition))) continue;
            for (frame = 0; frame < chunk; ++frame) {
                int32_t left = out[(at + frame) * 2] + fx_scale(scratch[frame * 2], instance->gain, instance->pan, 0);
                int32_t right = out[(at + frame) * 2 + 1] + fx_scale(scratch[frame * 2 + 1], instance->gain, instance->pan, 1);
                out[(at + frame) * 2] = (int16_t)(left < -32768 ? -32768 : left > 32767 ? 32767 : left);
                out[(at + frame) * 2 + 1] = (int16_t)(right < -32768 ? -32768 : right > 32767 ? 32767 : right);
            }
        }
        fx->frame += chunk; at += chunk; remaining -= chunk;
        fx_reap(fx);
    }
}

typedef struct FXCodec { const uint8_t *in; uint8_t *out; size_t at; } FXCodec;

static uint64_t fx_field(FXCodec *codec, uint64_t value, unsigned bytes) {
    unsigned i;
    if (codec->in) {
        value = 0;
        for (i = 0; i < bytes; ++i) value |= (uint64_t)codec->in[codec->at + i] << (8 * i);
    } else if (codec->out) {
        for (i = 0; i < bytes; ++i) codec->out[codec->at + i] = (uint8_t)(value >> (8 * i));
    }
    codec->at += bytes;
    return value;
}

static uint32_t fx_config(const PMEffects *fx) {
    uint32_t id = pm_resource_id(fx->blob, fx->blob_bytes) ^ fx->rate ^ fx->seed ^ fx->count;
    unsigned i, j;
    for (i = 0; i < fx->count; ++i) {
        const PMFXDefinition *definition = &fx->definition[i];
        id = (id ^ definition->priority) * 16777619u;
        id = (id ^ definition->cooldown) * 16777619u;
        id = (id ^ definition->period) * 16777619u;
        id = (id ^ definition->limit) * 16777619u;
        id = (id ^ definition->layer_count) * 16777619u;
        for (j = 0; j < definition->layer_count; ++j) {
            const PMFXLayer *layer = &definition->layer[j];
            id = (id ^ layer->index) * 16777619u;
            id = (id ^ layer->delay) * 16777619u;
            id = (id ^ layer->gain) * 16777619u;
            id = (id ^ (uint8_t)layer->pan) * 16777619u;
        }
    }
    return id;
}

static size_t fx_image_size(const PMEffects *fx) {
    size_t player = pm_state_save(&fx->player[0], NULL, 0);
    return player ? 4 + 4 + 8 + 8 + 2 + PM_FX_DEFINITIONS * 8 +
                    PM_FX_INSTANCES * 21 + player * PM_FX_INSTANCES + 4 : 0;
}

size_t pm_fx_save(const PMEffects *fx, uint8_t *out, size_t cap) {
    FXCodec codec = {NULL, out, 0};
    size_t player, total;
    unsigned i;
    if (!fx || !fx->configured || !(total = fx_image_size(fx))) return 0;
    if (!out) return total;
    if (cap < total) return 0;
    player = pm_state_save(&fx->player[0], NULL, 0);
    fx_field(&codec, 0x31584650u, 4); fx_field(&codec, fx_config(fx), 4);
    fx_field(&codec, fx->frame, 8); fx_field(&codec, fx->ordinal, 8); fx_field(&codec, fx->mask, 2);
    for (i = 0; i < PM_FX_DEFINITIONS; ++i) fx_field(&codec, fx->definition[i].last_play, 8);
    for (i = 0; i < PM_FX_INSTANCES; ++i) {
        const PMFXInstance *instance = &fx->instance[i];
        fx_field(&codec, instance->due, 8); fx_field(&codec, instance->ordinal, 8);
        fx_field(&codec, instance->definition, 1); fx_field(&codec, instance->layer, 1);
        fx_field(&codec, instance->state, 1); fx_field(&codec, instance->gain, 1); fx_field(&codec, (uint8_t)instance->pan, 1);
    }
    for (i = 0; i < PM_FX_INSTANCES; ++i) {
        if (pm_state_save(&fx->player[i], out + codec.at, player) != player) return 0;
        codec.at += player;
    }
    fx_field(&codec, pm_resource_id(out, codec.at), 4);
    return codec.at;
}

int pm_fx_load(PMEffects *fx, const uint8_t *in, size_t bytes) {
    PMEffects copy;
    FXCodec codec = {in, NULL, 0};
    size_t player, total;
    unsigned i;
    if (!fx || !fx->configured || !in || !(total = fx_image_size(fx)) || bytes != total) return 0;
    copy = *fx; player = pm_state_save(&copy.player[0], NULL, 0);
    if (fx_field(&codec, 0, 4) != 0x31584650u || fx_field(&codec, 0, 4) != fx_config(&copy)) return 0;
    copy.frame = fx_field(&codec, 0, 8); copy.ordinal = fx_field(&codec, 0, 8); copy.mask = (uint16_t)fx_field(&codec, 0, 2);
    for (i = 0; i < PM_FX_DEFINITIONS; ++i) copy.definition[i].last_play = fx_field(&codec, 0, 8);
    for (i = 0; i < PM_FX_INSTANCES; ++i) {
        PMFXInstance *instance = &copy.instance[i];
        instance->due = fx_field(&codec, 0, 8); instance->ordinal = fx_field(&codec, 0, 8);
        instance->definition = (uint8_t)fx_field(&codec, 0, 1); instance->layer = (uint8_t)fx_field(&codec, 0, 1);
        instance->state = (uint8_t)fx_field(&codec, 0, 1); instance->gain = (uint8_t)fx_field(&codec, 0, 1);
        instance->pan = (int8_t)fx_field(&codec, 0, 1);
        if (instance->state > FX_STOPPING || instance->gain > 100 || instance->pan < -100 || instance->pan > 100 ||
            (instance->state && (instance->definition >= copy.count || instance->layer >= copy.definition[instance->definition].layer_count))) return 0;
    }
    for (i = 0; i < PM_FX_INSTANCES; ++i) {
        if (!pm_state_load(&copy.player[i], in + codec.at, player)) return 0;
        codec.at += player;
    }
    if (fx_field(&codec, 0, 4) != pm_resource_id(in, bytes - 4) || codec.at != bytes) return 0;
    *fx = copy;
    return 1;
}
