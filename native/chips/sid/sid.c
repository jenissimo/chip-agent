#include "sid.h"

#include <string.h>

#define SID_PAL_MILLIHZ 985248401u
#define SID_PHASE_MASK 0xFFFFFFu
#define SID_NOISE_MASK 0x7FFFFFu
#define SID_NOISE_RESET 0x7ffff8u

static const uint16_t sid_rate[16] = {
    9,32,63,95,149,220,267,313,392,977,1954,3126,3907,11720,19532,31251
};

static uint8_t decay_period(uint8_t env) {
    if (env > 0x5d) return 1;
    if (env > 0x36) return 2;
    if (env > 0x1a) return 4;
    if (env > 0x0e) return 8;
    if (env > 0x06) return 16;
    return 30;
}

static uint16_t frequency(const SidState *sid, unsigned voice) {
    unsigned base = voice * 7;
    return (uint16_t)sid->regs[base] | ((uint16_t)sid->regs[base + 1] << 8);
}

static uint8_t control(const SidState *sid, unsigned voice) { return sid->regs[voice * 7 + 4]; }

static uint8_t env_rate(const SidState *sid, unsigned voice, unsigned state) {
    unsigned base = voice * 7;
    uint8_t ad = sid->regs[base + 5], sr = sid->regs[base + 6];
    return state == 0 ? ad >> 4 : (state == 1 ? ad & 15 : sr & 15);
}

static void gate(SidState *sid, unsigned voice, uint8_t value) {
    PMSidVoice *v = &sid->voice[voice];
    uint8_t next = value & 1;
    if (next == v->gate) return;
    v->gate = next;
    v->state = next ? 0 : 2;
    v->rate_count = v->exp_count = 0;
}

static void envelope(SidState *sid, unsigned voice) {
    PMSidVoice *v = &sid->voice[voice];
    uint8_t sustain = (uint8_t)((sid->regs[voice * 7 + 6] >> 4) * 17);
    if (++v->rate_count < sid_rate[env_rate(sid, voice, v->state)]) return;
    v->rate_count = 0;
    if (v->state == 0) {
        if (v->env < 255) ++v->env;
        if (v->env == 255) v->state = 1;
    } else if (v->env && !(v->state == 1 && v->env <= sustain)) {
        if (++v->exp_count >= decay_period(v->env)) { v->exp_count = 0; --v->env; }
    }
}

static uint8_t noise(const PMSidVoice *v) {
    uint32_t x = v->noise;
    return (uint8_t)(((x >> 15) & 0x80) | ((x >> 14) & 0x40) |
        ((x >> 11) & 0x20) | ((x >> 9) & 0x10) | ((x >> 8) & 8) |
        ((x >> 5) & 4) | ((x >> 3) & 2) | ((x >> 2) & 1));
}

static uint16_t triangle(uint32_t phase, uint32_t source, uint8_t ring) {
    uint16_t output;
    if (ring) phase ^= source & 0x800000u;
    output = ((uint16_t)(phase >> 11)) & 0xfffu;
    return (phase & 0x800000u) ? (uint16_t)(output ^ 0xfffu) : output;
}

static uint16_t oscillator_output(const SidState *sid, unsigned voice) {
    const PMSidVoice *v = &sid->voice[voice];
    uint8_t c = control(sid, voice), forms = c >> 4;
    uint16_t output = 0xfffu;
    uint16_t pulse = (uint16_t)sid->regs[voice * 7 + 2] |
        ((uint16_t)(sid->regs[voice * 7 + 3] & 15) << 8);
    if (!forms) return 0;
    if (forms & 1) output &= triangle(v->phase, sid->voice[(voice + 2) % 3].phase, c & 4);
    if (forms & 2) output &= (uint16_t)(v->phase >> 12);
    if (forms & 4) output &= (v->phase >> 12) >= pulse ? 0xfffu : 0;
    if (forms & 8) output &= (uint16_t)noise(v) << 4;
    return output;
}

static int32_t voice_output(const SidState *sid, unsigned voice) {
    const PMSidVoice *v = &sid->voice[voice];
    if (!(control(sid, voice) >> 4)) return 0;
    return (((int32_t)oscillator_output(sid, voice) - 2048) * v->env) >> 4;
}

static void cycle(SidState *sid) {
    uint32_t old[3];
    uint8_t crossed[3];
    int32_t input[3];
    unsigned i;
    for (i = 0; i < 3; ++i) {
        PMSidVoice *v = &sid->voice[i];
        old[i] = v->phase;
        if (control(sid, i) & 8) {
            v->phase = 0;
            v->noise = SID_NOISE_RESET;
        } else {
            v->phase = (v->phase + frequency(sid, i)) & SID_PHASE_MASK;
            if (!(old[i] & 0x080000u) && (v->phase & 0x080000u)) {
                uint32_t bit = ((v->noise >> 22) ^ (v->noise >> 17)) & 1;
                v->noise = ((v->noise << 1) | bit) & SID_NOISE_MASK;
            }
        }
        crossed[i] = !(old[i] & 0x800000u) && (v->phase & 0x800000u);
    }
    for (i = 0; i < 3; ++i) {
        unsigned source = (i + 2) % 3;
        unsigned source_source = (source + 2) % 3;
        if (crossed[source] && (control(sid, i) & 2) && !(control(sid, i) & 8) &&
            !(crossed[source_source] && (control(sid, source) & 2)))
            sid->voice[i].phase = 0;
    }
    for (i = 0; i < 3; ++i) {
        envelope(sid, i);
        input[i] = (sid->mute_mask & ((uint64_t)1 << i)) ? 0 : voice_output(sid, i);
    }
    sid->last = sid_filter_tick(&sid->filter, input[0], input[1], input[2]);
}

static void reset(void *state) { pm_sid_configure(state, PM_SID_6581, SID_PAL_MILLIHZ); }

static void write_register(void *state, uint16_t address, uint8_t value) {
    SidState *sid = state;
    unsigned voice;
    if (address >= 25) return;
    if (address >= 21) {
        sid->regs[address] = value;
        sid_filter_write(&sid->filter, address, value);
        return;
    }
    voice = address / 7;
    if (address % 7 == 3) value &= 15;
    sid->regs[address] = value;
    if (address % 7 == 4) gate(sid, voice, value);
}

static void set_mute(void *state, uint64_t mask) { ((SidState *)state)->mute_mask = mask & 7; }

static void step(void *state, uint32_t clocks, int32_t *left, int32_t *right) {
    SidState *sid = state;
    int64_t total = 0;
    uint32_t i;
    for (i = 0; i < clocks; ++i) { cycle(sid); total += sid->last; }
    if (clocks) sid->last = (int32_t)(total / clocks);
    *left = *right = sid->last;
}

void pm_sid_configure(SidState *sid, unsigned model, uint32_t clock_millihz) {
    unsigned i;
    if (!sid) return;
    memset(sid, 0, sizeof(*sid));
    sid->model = model == PM_SID_8580 ? PM_SID_8580 : PM_SID_6581;
    sid->clock_millihz = clock_millihz ? clock_millihz : SID_PAL_MILLIHZ;
    for (i = 0; i < 3; ++i) {
        sid->voice[i].noise = SID_NOISE_RESET;
        sid->voice[i].state = 2;
    }
    sid_filter_init(&sid->filter, sid->model, sid->clock_millihz);
}

uint8_t pm_sid_read(const SidState *sid, uint16_t address) {
    if (!sid) return 0;
    if (address == 27) return (uint8_t)(oscillator_output(sid, 2) >> 4);
    if (address == 28) return sid->voice[2].env;
    return address < 25 ? sid->regs[address] : 0;
}

const PMChipBackend pm_sid_backend = {
    {PM_CHIP_API_VERSION, sizeof(SidState), PM_CHIP_CAP_VOICE_MASK | PM_CHIP_CAP_REGISTER_TRACE,
     "sid-6581"}, reset, write_register, set_mute, step
};
