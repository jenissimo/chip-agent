/* PMS1 is a little-endian state image. Static PM metadata and pointers are
   supplied by the already validated resource, never by the snapshot. */
#include "pm_state.h"

uint32_t pm_resource_id(const uint8_t *data, size_t size) {
    uint32_t id = 2166136261u;
    while (size--) id = (id ^ *data++) * 16777619u;
    return id;
}

static size_t blob_size(const PM *p) {
#ifndef PM_NO_PATCHES
    if (p->patch_count) {
        const uint8_t *last = p->patch_area + p->patch_offsets[p->patch_count - 1];
        return (size_t)(last - p->blob) + 4 + 4u * last[1];
    }
#endif
    if (p->sfx_count) {
        const uint8_t *last = p->sfx[p->sfx_count - 1];
        return (size_t)(last - p->blob) + 19 + 4u * last[18];
    }
    return (size_t)(p->patterns - p->blob) + 4u*p->voice_count*p->rows_per_pattern*p->blob[7];
}

typedef struct {
    const uint8_t *in;
    uint8_t *out;
    size_t pos;
} Codec;

/* Both directions use the same field list. Check the exact length first. */
static uint32_t field(Codec *c, uint32_t value, unsigned bytes) {
    unsigned i;
    if (c->in) {
        value = 0;
        for (i = 0; i < bytes; ++i) value |= (uint32_t)c->in[c->pos+i] << (8*i);
    } else if (c->out) {
        for (i = 0; i < bytes; ++i) c->out[c->pos+i] = (uint8_t)(value >> (8*i));
    }
    c->pos += bytes;
    return value;
}

#define U8(x)  ((x) = (uint8_t)field(c, (x), 1))
#define U16(x) ((x) = (uint16_t)field(c, (uint32_t)(x), 2))
#define U32(x) ((x) = field(c, (uint32_t)(x), 4))

static int voice(Codec *c, PM *p, PMVoice *v) {
    U32(v->phase); U32(v->increment); U32(v->noise);
    U16(v->gain); U16(v->target); U8(v->wave); U8(v->active);
    if (v->gain > 32767 || v->target > 32767 || v->wave > 3 || v->active > 1) return 0;
#ifndef PM_NO_PATCHES
    uint8_t index = 0;
    if (!c->in && v->patch) {
        for (index = 1; index <= p->patch_count; ++index)
            if (v->patch == p->patch_area + p->patch_offsets[index-1]) break;
    }
    U8(index); U32(v->patch_time); U8(v->patch_step); U8(v->patch_ticks);
    U8(v->patch_note); U8(v->patch_level); U8(v->patch_releasing);
    if (index > p->patch_count) return 0;
    v->patch = index ? p->patch_area + p->patch_offsets[index-1] : NULL;
    if (index && (v->patch_step >= v->patch[1] || !v->patch_ticks ||
                  v->patch_time >= p->sample_rate*v->patch[0] ||
                  !v->patch_note || v->patch_note > 127 || v->patch_level > 100 ||
                  v->patch_releasing > 1)) return 0;
#else
    (void)p;
#endif
    return 1;
}

static int state(Codec *c, PM *p) {
    unsigned i;
    uint32_t resource = pm_resource_id(p->blob, blob_size(p));
    if (field(c, 0x31534d50u, 4) != 0x31534d50u ||
        field(c, resource, 4) != resource || field(c, p->sample_rate, 4) != p->sample_rate) return 0;
    U32(p->music_time); U32(p->rng); U8(p->order); U8(p->row); U8(p->pattern);
    U8(p->started); U16(p->output_mask); U16(p->music_gain); U16(p->music_target);
    if (!p->rng || p->music_time >= p->music_denominator || p->order >= p->order_length ||
        p->row >= p->rows_per_pattern || p->pattern >= p->blob[7] || p->started > 1 ||
        p->output_mask > PM_MASK_ALL || p->music_gain > 32767 || p->music_target > 32767) return 0;
    for (i = 0; i < p->voice_count; ++i)
        if (!voice(c, p, &p->music[i])) return 0;
    for (i = 0; i < PM_SFX_SLOTS; ++i) {
        PMSfxSlot *s = &p->sfx_slots[i];
        U32(s->time); U8(s->def); U8(s->row); U8(s->active);
        if (s->active > 1 || (s->active && (s->def >= p->sfx_count ||
            s->row > p->sfx[s->def][18] || s->time >= p->sample_rate*p->sfx[s->def][17]))) return 0;
        if (!voice(c, p, &s->voice) || !voice(c, p, &s->tail)) return 0;
    }
    return 1;
}

static size_t image_size(const PM *p) {
#ifdef PM_NO_PATCHES
    const unsigned voice_bytes = 18;
#else
    const unsigned voice_bytes = 28;
#endif
    return 30 + voice_bytes*p->voice_count + PM_SFX_SLOTS*(7 + 2*voice_bytes) + 4;
}

size_t pm_state_save(const PM *p, uint8_t *out, size_t cap) {
    Codec cursor = {NULL, out, 0};
    PM copy;
    if (!p || !p->blob || p->sample_rate > UINT32_MAX / 255u) return 0;
    if (!out) return image_size(p);
    if (cap < image_size(p)) return 0;
    copy = *p;
    if (!state(&cursor, &copy)) return 0;
    field(&cursor, pm_resource_id(out, cursor.pos), 4);
    return cursor.pos;
}

int pm_state_load(PM *p, const uint8_t *in, size_t bytes) {
    Codec cursor = {in, NULL, 0};
    PM copy;
    if (!p || !p->blob || !in || p->sample_rate > UINT32_MAX / 255u || bytes != image_size(p)) return 0;
    copy = *p;
    if (!state(&cursor, &copy) ||
        field(&cursor, 0, 4) != pm_resource_id(in, bytes-4)) return 0;
    *p = copy;
    return 1;
}
