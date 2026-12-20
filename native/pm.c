#include "pm.h"

#include <string.h>

enum { SFX_PRIORITY = 16, SFX_STEP, SFX_ROWS, SFX_CELLS };
enum { PATCH_MS, PATCH_STEPS, PATCH_LOOP, PATCH_RELEASE, PATCH_CELLS };
enum { PM_HEADER = 12, PM_CELL = 4, PM_DECLICK = 32 };
enum { PM01_MAX_BYTES = 74476, PM02_MAX_BYTES = 82796 };

static uint16_t pm_u16le(const uint8_t *p) {
    return (uint16_t)(p[0] | ((uint16_t)p[1] << 8));
}

static uint32_t pm_note_increment(uint8_t note, uint32_t sample_rate);

static uint32_t pm_random(PM *pm) {
    /* xorshift32. A zero seed is mapped to a fixed non-zero state. */
    uint32_t x = pm->rng;
    x ^= x << 13;
    x ^= x >> 17;
    x ^= x << 5;
    pm->rng = x;
    return x;
}

static int pm_cell_valid(const uint8_t *c, uint8_t patches) {
    if (!(c[0] <= 127 || c[0] == 255) || c[2] > 100 || c[3] > 100) return 0;
    if (c[1] > 3 && (c[1] < 128 || c[1] >= 128u + patches)) return 0;
    return (c[0] != 0 && c[0] != 255) || (c[1] == 0 && c[2] == 0 && c[3] == 100);
}

#ifndef PM_NO_PATCHES
static uint8_t pm_clamp_note(int note) {
    if (note < 1) return 1;
    return note > 127 ? 127 : (uint8_t)note;
}

static void pm_patch_step(PM *pm, PMVoice *v) {
    const uint8_t *step = v->patch + PATCH_CELLS + (size_t)v->patch_step * PM_CELL;
    v->increment = pm_note_increment(pm_clamp_note((int)v->patch_note + (int8_t)step[2]), pm->sample_rate);
    v->wave = step[1];
    v->target = (int32_t)(327u * (uint32_t)v->patch_level * (uint32_t)step[3] / 100u);
    v->patch_ticks = step[0];
    v->active = 1;
}

static void pm_patch_start(PM *pm, PMVoice *v, const uint8_t *patch, uint8_t note, uint8_t volume) {
    v->patch = patch;
    v->patch_note = note;
    v->patch_level = volume;
    v->patch_step = 0;
    v->patch_ticks = 0;
    v->patch_time = 0;
    v->patch_releasing = 0;
    v->active = 1;
    if (!v->noise) v->noise = 1;
    pm_patch_step(pm, v);
}

static void pm_patch_off(PM *pm, PMVoice *v) {
    uint8_t release;
    (void)pm;
    if (!v->patch) {
        v->target = 0;
        return;
    }
    if (v->patch_releasing) return;
    release = v->patch[PATCH_RELEASE];
    if (release == 255) {
        v->target = 0;
        v->patch = NULL;
        return;
    }
    v->patch_releasing = 1;
    v->patch_step = release;
    v->patch_ticks = 0;
    v->patch_time = 0;
    pm_patch_step(pm, v);
}

static void pm_patch_tick(PM *pm, PMVoice *v) {
    const uint8_t *patch;
    uint64_t period;
    uint8_t next, release, loop, count;
    if (!(patch = v->patch)) return;
    period = (uint64_t)pm->sample_rate * patch[PATCH_MS];
    v->patch_time += 1000;
    if (v->patch_time < period) return;
    v->patch_time -= period;
    if (--v->patch_ticks) return;
    count = patch[PATCH_STEPS];
    loop = patch[PATCH_LOOP];
    release = patch[PATCH_RELEASE];
    next = (uint8_t)(v->patch_step + 1u);
    if (v->patch_releasing) {
        if (next >= count) {
            v->patch = NULL;
            v->target = 0;
            return;
        }
    } else if (release != 255 && next >= release) {
        next = loop != 255 ? loop : (uint8_t)(release - 1u);
    } else if (next >= count) {
        next = loop != 255 ? loop : (uint8_t)(count - 1u);
    }
    if (next == v->patch_step) {
        v->patch_ticks = patch[PATCH_CELLS + (size_t)next * PM_CELL];
        return;
    }
    v->patch_step = next;
    pm_patch_step(pm, v);
}

static void pm_patch_tail(PMVoice *tail) {
    tail->patch = NULL;
    tail->target = 0;
}
#else
#define pm_patch_tick(pm, v) ((void)0)
#endif

static uint32_t pm_note_increment(uint8_t note, uint32_t sample_rate) {
    /* Q16.16 Hertz for C4 through B4, transposed only by exact octaves. */
    static const uint32_t c4[12] = {
        17145893u, 18165441u, 19245614u, 20390018u, 21602472u, 22887021u,
        24247954u, 25689813u, 27217409u, 28835840u, 30550508u, 32367136u
    };
    uint64_t hz = c4[note % 12u];
    int octave = (int)(note / 12u) - 5;
    if (octave >= 0) hz <<= octave;
    else hz >>= -octave;
    return (uint32_t)((hz << 16) / sample_rate);
}

static void pm_apply(PM *pm, PMVoice *v, const uint8_t *c) {
    uint8_t note = c[0];
    if (note == 0) return;
    if (note == 255) {
#ifndef PM_NO_PATCHES
        pm_patch_off(pm, v);
#else
        v->target = 0;
#endif
        return;
    }
    if (c[3] != 100 && (pm_random(pm) % 100u) >= c[3]) return;
    if (!v->active && !v->gain) v->phase = 0;
#ifndef PM_NO_PATCHES
    if (c[1] >= 128) {
        pm_patch_start(pm, v, pm->patch_area + pm->patch_offsets[c[1] - 128u], note, c[2]);
        return;
    }
    v->patch = NULL;
#endif
    v->increment = pm_note_increment(note, pm->sample_rate);
    v->wave = c[1];
    v->target = (int32_t)c[2] * 327;
    v->active = 1;
    if (!v->noise) v->noise = 1;
}

static void pm_tick_music(PM *pm) {
    const uint8_t *order = pm->blob + PM_HEADER;
    uint8_t voice;
    const uint8_t *base;
    if (pm->row == 0) {
        uint8_t a = order[(size_t)pm->order * 2];
        uint8_t b = order[(size_t)pm->order * 2 + 1];
        pm->pattern = a == b ? a : ((pm_random(pm) & 1u) ? b : a);
    }
    base = pm->patterns + (((size_t)pm->pattern * pm->voice_count * pm->rows_per_pattern + pm->row) * PM_CELL);
    for (voice = 0; voice < pm->voice_count; ++voice)
        pm_apply(pm, &pm->music[voice], base + (size_t)voice * pm->rows_per_pattern * PM_CELL);
    ++pm->row;
    if (pm->row == pm->rows_per_pattern) {
        pm->row = 0;
        pm->order = (uint8_t)((pm->order + 1) % pm->order_length);
    }
}

static void pm_tick_sfx(PM *pm, PMSfxSlot *slot) {
    const uint8_t *def = pm->sfx[slot->def];
    if (slot->row >= def[SFX_ROWS]) {
#ifndef PM_NO_PATCHES
        pm_patch_off(pm, &slot->voice);
#else
        slot->voice.target = 0;
#endif
        slot->active = 0;
        return;
    }
    pm_apply(pm, &slot->voice, def + SFX_CELLS + (size_t)slot->row * PM_CELL);
    ++slot->row;
}

static int32_t pm_voice_sample(PMVoice *v) {
    int32_t raw;
    uint32_t old, p;
    if (!v->active && !v->gain) return 0;
    if (v->gain < v->target) {
        v->gain += (v->target - v->gain + PM_DECLICK - 1) / PM_DECLICK;
    } else if (v->gain > v->target) {
        v->gain -= (v->gain - v->target + PM_DECLICK - 1) / PM_DECLICK;
    }
    if (!v->gain && !v->target) {
        v->active = 0;
        return 0;
    }
    old = v->phase;
    v->phase += v->increment;
    p = v->phase;
    if (v->wave == 0) raw = (p & 0x80000000u) ? -32767 : 32767;
    else if (v->wave == 1) {
        uint32_t triangle = (p & 0x80000000u) ? ~p : p;
        raw = (int32_t)(triangle >> 15) - 32768;
    }
    else if (v->wave == 2) raw = (int32_t)(p >> 16) - 32768;
    else {
        if (p < old) v->noise = (v->noise >> 1) ^ (uint32_t)(-(int32_t)(v->noise & 1u) & 0xd0000001u);
        raw = (v->noise & 1u) ? 32767 : -32767;
    }
    return (raw * v->gain) >> 15;
}

static int16_t pm_clip(int32_t sample) {
    if (sample > 32767) return 32767;
    if (sample < -32768) return -32768;
    return (int16_t)sample;
}

size_t pm_size(void) { return sizeof(PM); }

int pm_init(PM *pm, const uint8_t *blob, size_t blob_size,
            uint32_t sample_rate, uint32_t seed) {
    size_t patterns_size, offset, cells, i;
    uint16_t bpm;
    uint8_t rows, patterns, sfx_count, voices, orders, patch_count = 0;
#ifndef PM_NO_PATCHES
    int is_pm02;
#endif
    if (!pm || !blob || sample_rate < 1000 || blob_size < PM_HEADER) return 0;
#ifndef PM_NO_PATCHES
    is_pm02 = !memcmp(blob, "PM02", 4);
    if (!is_pm02 && memcmp(blob, "PM01", 4) != 0) return 0;
    patch_count = blob[11];
    if ((!is_pm02 && patch_count) || (is_pm02 && (!patch_count || patch_count > PM_MAX_PATCHES)) ||
        blob_size > (is_pm02 ? PM02_MAX_BYTES : PM01_MAX_BYTES)) return 0;
#else
    if (memcmp(blob, "PM01", 4) != 0 || blob[11] != 0 || blob_size > PM01_MAX_BYTES) return 0;
#endif
    bpm = pm_u16le(blob + 4);
    rows = blob[6]; patterns = blob[7]; sfx_count = blob[8]; voices = blob[9]; orders = blob[10];
    if (bpm < 30 || bpm > 300 || !rows || rows > 64 || !patterns || patterns > 32 ||
        sfx_count > PM_MAX_SFX || !voices || voices > PM_MAX_MUSIC_VOICES || !orders || orders > 64) return 0;
    offset = PM_HEADER + (size_t)orders * 2;
    cells = (size_t)patterns * voices * rows;
    patterns_size = cells * PM_CELL;
    if (offset > blob_size || patterns_size > blob_size - offset) return 0;
    for (i = 0; i < (size_t)orders * 2; ++i) if (blob[PM_HEADER + i] >= patterns) return 0;
    for (i = 0; i < cells; ++i) if (!pm_cell_valid(blob + offset + i * PM_CELL, patch_count)) return 0;
    memset(pm, 0, sizeof(*pm));
    pm->blob = blob; pm->patterns = blob + offset;
    pm->sample_rate = sample_rate; pm->rng = seed ? seed : 0x6d2b79f5u;
    pm->bpm = bpm; pm->rows_per_pattern = rows;
    pm->voice_count = voices; pm->order_length = orders;
    pm->output_mask = PM_MASK_ALL;
    pm->music_gain = pm->music_target = 32767;
    pm->music_denominator = (uint64_t)sample_rate * 60u;
    offset += patterns_size;
    for (i = 0; i < sfx_count; ++i) {
        const uint8_t *def = blob + offset;
        size_t bytes, j;
        if (blob_size - offset < SFX_CELLS) return 0;
        bytes = (size_t)def[SFX_ROWS] * PM_CELL;
        offset += SFX_CELLS;
        if (!def[SFX_STEP] || !def[SFX_ROWS] || def[SFX_ROWS] > 64 || bytes > blob_size - offset) return 0;
        if (!def[0] || def[15]) return 0;
        for (j = 0; def[j]; ++j)
            if (def[j] < 33 || def[j] > 126 || def[j] == '@') return 0;
        for (; j < 16; ++j) if (def[j]) return 0;
        for (j = 0; j < i; ++j) if (!memcmp(pm->sfx[j], def, 16)) return 0;
        for (j = 0; j < bytes; j += PM_CELL) if (!pm_cell_valid(blob + offset + j, patch_count)) return 0;
        pm->sfx[i] = def;
        offset += bytes;
    }
#ifndef PM_NO_PATCHES
    pm->patch_area = blob + offset;
    for (i = 0; i < patch_count; ++i) {
        const uint8_t *patch = blob + offset;
        size_t bytes, step;
        if (blob_size - offset < PATCH_CELLS) return 0;
        bytes = PATCH_CELLS + (size_t)patch[PATCH_STEPS] * PM_CELL;
        if (!patch[PATCH_MS] || !patch[PATCH_STEPS] || patch[PATCH_STEPS] > 64 ||
            bytes > blob_size - offset) return 0;
        if ((patch[PATCH_LOOP] != 255 && patch[PATCH_LOOP] >= patch[PATCH_STEPS]) ||
            (patch[PATCH_RELEASE] != 255 &&
             (!patch[PATCH_RELEASE] || patch[PATCH_RELEASE] >= patch[PATCH_STEPS])) ||
            (patch[PATCH_LOOP] != 255 && patch[PATCH_RELEASE] != 255 &&
             patch[PATCH_LOOP] >= patch[PATCH_RELEASE])) return 0;
        for (step = 0; step < patch[PATCH_STEPS]; ++step) {
            const uint8_t *entry = patch + PATCH_CELLS + step * PM_CELL;
            if (!entry[0] || entry[1] > 3 || (int8_t)entry[2] < -96 ||
                (int8_t)entry[2] > 96 || entry[3] > 100) return 0;
        }
        pm->patch_offsets[i] = (uint16_t)(patch - pm->patch_area);
        offset += bytes;
    }
    pm->patch_count = patch_count;
#endif
    if (offset != blob_size) return 0;
    pm->sfx_count = sfx_count;
    for (i = 0; i < voices; ++i) pm->music[i].noise = (uint32_t)(i + 1);
    pm_tick_music(pm);
    return 1;
}

void pm_restart(PM *pm, uint32_t seed) {
    unsigned i;
    if (!pm || !pm->blob) return;
    pm->rng = seed ? seed : 0x6d2b79f5u;
    pm->music_time = 0;
    pm->started = pm->order = pm->row = 0;
    pm->output_mask = PM_MASK_ALL;
    pm->music_gain = pm->music_target = 32767;
    memset(pm->music, 0, sizeof(pm->music));
    memset(pm->sfx_slots, 0, sizeof(pm->sfx_slots));
    for (i = 0; i < pm->voice_count; ++i) pm->music[i].noise = i+1;
    pm_tick_music(pm);
}

void pm_music(PM *pm, int enabled) {
    if (!pm) return;
    pm->music_target = enabled ? 32767 : 0;
    if (!pm->started) pm->music_gain = pm->music_target;
}

void pm_mask(PM *pm, uint16_t mask) {
    if (pm) pm->output_mask = (uint16_t)(mask & PM_MASK_ALL);
}

int pm_sfx_find(const PM *pm, const char *name) {
    uint8_t i;
    if (!pm || !name) return -1;
    for (i = 0; i < pm->sfx_count; ++i)
        if (!strcmp(name, (const char *)pm->sfx[i])) return i;
    return -1;
}

int pm_sfx(PM *pm, const char *name) {
    return pm_sfx_index(pm, (unsigned)pm_sfx_find(pm, name));
}

int pm_sfx_index(PM *pm, unsigned i) {
    uint8_t n;
    PMSfxSlot *slot;
    if (!pm || i >= pm->sfx_count) return 0;

    slot = pm->sfx_slots;
    for (n = 0; n < PM_SFX_SLOTS; ++n) {
        PMSfxSlot *candidate = &pm->sfx_slots[n];
        if (!candidate->active) { slot = candidate; break; }
        if (pm->sfx[candidate->def][SFX_PRIORITY] < pm->sfx[slot->def][SFX_PRIORITY])
            slot = candidate;
    }
    if (slot->active && pm->sfx[i][SFX_PRIORITY] <= pm->sfx[slot->def][SFX_PRIORITY]) return 0;
    slot->tail = slot->voice;
#ifndef PM_NO_PATCHES
    pm_patch_tail(&slot->tail);
#else
    slot->tail.target = 0;
#endif
    memset(&slot->voice, 0, sizeof(slot->voice));
    slot->time = slot->row = 0;
    slot->active = 1;
    slot->def = (uint8_t)i;
    slot->voice.noise = 0x9e3779b9u + i + (uint32_t)(slot - pm->sfx_slots);
    pm_tick_sfx(pm, slot);
    return 1;
}

void pm_stop_sfx(PM *pm) {
    unsigned i;
    if (!pm) return;
    for (i = 0; i < PM_SFX_SLOTS; ++i) {
        PMSfxSlot *s = &pm->sfx_slots[i];
        if (!s->active) continue;
        s->active = 0;
#ifndef PM_NO_PATCHES
        pm_patch_off(pm, &s->voice);
#else
        s->voice.target = 0;
#endif
    }
}

/* Only the note scheduler consumes music RNG. Process voices in small runs
   up to that boundary. SFX still advance in frame/slot order before the row. */
void pm_render(PM *pm, int16_t *out, uint32_t frames) {
    enum { BLOCK = 32 };
    if (!pm || !out || !frames) return;
    pm->started = 1;
    const uint32_t step = pm->bpm * 4u;
    while (frames) {
        int32_t bus[BLOCK] = {0};
        uint32_t n = frames < BLOCK ? frames : BLOCK;
        uint64_t left = pm->music_denominator - pm->music_time;
        if (left < n * step) n = ((uint32_t)left + step - 1) / step;
        for (unsigned i = 0; i < pm->voice_count; ++i) {
            PMVoice *v = &pm->music[i];
            int audible = (pm->output_mask >> i) & 1;
#ifndef PM_NO_PATCHES
            if (v->patch) {
                /* A patch clock almost always spans many complete blocks. */
                uint64_t end = v->patch_time + n * 1000u;
                if (end >= (uint64_t)pm->sample_rate * v->patch[PATCH_MS]) {
                    for (uint32_t j = 0; j < n; ++j) {
                        bus[j] += audible * pm_voice_sample(v);
                        pm_patch_tick(pm, v);
                    }
                    continue;
                }
                v->patch_time = end;
            }
#endif
            if (v->active || v->gain)
                for (uint32_t j = 0; j < n; ++j)
                    bus[j] += audible * pm_voice_sample(v);
        }
        if (pm->music_gain != 32767 || pm->music_target != 32767) {
            for (uint32_t j = 0; j < n; ++j) {
                int32_t diff = pm->music_target - pm->music_gain;
                pm->music_gain += diff >= 0 ? (diff+PM_DECLICK-1)/PM_DECLICK
                                            : -((-diff+PM_DECLICK-1)/PM_DECLICK);
                if (pm->music_gain != 32767)
                    bus[j] = (int32_t)(((int64_t)bus[j] * pm->music_gain) >> 15);
            }
        }
        unsigned live = 0;
        for (unsigned i = 0; i < PM_SFX_SLOTS; ++i) {
            PMSfxSlot *s = &pm->sfx_slots[i];
            uint64_t end = s->time + n * 1000u;
            if (!s->active && !s->voice.gain && !s->tail.gain
#ifndef PM_NO_PATCHES
                && !s->voice.patch
#endif
            ) continue;
            /* Slot order matters when events draw randomness. Only detach
               a complete span with neither an SFX nor a patch boundary. */
            if ((s->active && end >= (uint64_t)pm->sample_rate * pm->sfx[s->def][SFX_STEP])
#ifndef PM_NO_PATCHES
                || (s->voice.patch && s->voice.patch_time + n * 1000u >=
                    (uint64_t)pm->sample_rate * s->voice.patch[PATCH_MS])
#endif
            ) {
                live |= 1u << i;
                continue;
            }
            if (s->active) s->time = end;
#ifndef PM_NO_PATCHES
            if (s->voice.patch) s->voice.patch_time += n * 1000u;
#endif
            int audible = !!(pm->output_mask & PM_MASK_SFX);
            for (uint32_t j = 0; j < n; ++j)
                bus[j] += audible * pm_voice_sample(&s->voice);
            if (s->tail.active || s->tail.gain)
                for (uint32_t j = 0; j < n; ++j)
                    bus[j] += audible * pm_voice_sample(&s->tail);
        }
        if (live) for (uint32_t j = 0; j < n; ++j) {
            int32_t fx = 0;
            for (unsigned i = 0; i < PM_SFX_SLOTS; ++i) {
                if (!(live & (1u << i))) continue;
                PMSfxSlot *s = &pm->sfx_slots[i];
                fx += pm_voice_sample(&s->voice);
                if (s->tail.gain || s->tail.active) fx += pm_voice_sample(&s->tail);
                pm_patch_tick(pm, &s->voice);
                if (s->active) {
                    uint64_t period = (uint64_t)pm->sample_rate * pm->sfx[s->def][SFX_STEP];
                    s->time += 1000;
                    if (s->time >= period) {
                        s->time -= period;
                        pm_tick_sfx(pm,s);
                    }
                }
            }
            if (pm->output_mask & PM_MASK_SFX) bus[j] += fx;
        }
        for (uint32_t j = 0; j < n; ++j) {
            int16_t sample = pm_clip(bus[j] / 10);
            *out++ = sample;
            *out++ = sample;
        }
        frames -= n;
        pm->music_time += n * step;
        if (pm->music_time >= pm->music_denominator) {
            pm->music_time -= pm->music_denominator;
            pm_tick_music(pm);
        }
    }
}
