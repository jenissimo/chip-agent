// ChipAgent OPL2 / OPL3. Operator state lives in channel order. Decoding
// register changes outside the sample loop keeps pitch and EG work bounded.
#include "opl.h"
#include "../fm_math.h"
#include <algorithm>
#include <cstdlib>
#include <new>

namespace {
enum { OPL2_SAMPLE_CLOCKS = 72, OPL3_SAMPLE_CLOCKS = 288 };
static int sat(int x) { return std::clamp(x, -32768, 32767); }

struct Operator {
    enum Stage { attack, decay, sustain, release };
    unsigned phase = 0, loss = 1023, increment = 0, level = 0;
    unsigned multiplier = 0, target = 0, rates[4]{}, shape = 0;
    Stage stage = release;
    bool gate = false, vibrato = false, tremolo = false;

    void setup(const uint8_t *p, unsigned number, unsigned octave, unsigned code, unsigned waves) {
        unsigned mode = p[0x20], volume = p[0x40], ad = p[0x60], sr = p[0x80];
        unsigned ratio = mode & 15;
        if (ratio >= 10)
            ratio &= ~1u;
        if (ratio == 14)
            ratio = 15;
        multiplier = ratio ? ratio * 2 : 1;
        increment = ((number << octave) * multiplier) >> 1;
        tremolo = mode & 128;
        vibrato = mode & 64;
        shape = p[0xe0] & waves;
        unsigned scale = code >> ((mode & 16) ? 0 : 2);
        auto rate = [scale](unsigned x) { return x ? std::min(63u, 4 * x + scale) : 0; };
        rates[attack] = rate(ad >> 4);
        rates[decay] = rate(ad & 15);
        rates[release] = rate(sr & 15);
        rates[sustain] = mode & 32 ? 0 : rates[release];
        target = (sr >= 240 ? 31 : sr >> 4) * 32;
        level = (volume & 63) * 8;
        if (volume >= 64) {
            // Rounded pitch attenuation in 0.75 dB units, referenced to octave 7.
            static constexpr int pitch[] = {0, 24, 32, 37, 40, 43, 45, 47, 48, 50, 51, 52, 53, 54, 55, 56};
            int slope = ((volume >> 5) & 2) | (volume >> 7);
            level += std::max(0, pitch[number >> 6] - 8 * (7 - int(octave))) << slope;
        }
    }
    void clock(bool on, unsigned tick, int pitchDelta) {
        if (on != gate) {
            gate = on;
            stage = on ? attack : release;
            if (on) {
                phase = 0;
                if (rates[attack] >= 62)
                    loss = 0;
            }
        }
        if (stage == attack && !loss)
            stage = decay;
        if (stage == decay && loss >= target)
            stage = sustain;
        unsigned amount = fm::increment(rates[stage], tick);
        if (stage != attack)
            loss = std::min(1023u, loss + amount);
        else if (rates[attack] < 62)
            loss -= ((loss + 1) * amount + 15) >> 4;
        phase += increment + (vibrato ? (pitchDelta * int(multiplier) >> 1) : 0);
    }
    int output(unsigned p, unsigned am) const {
        if (loss > 896)
            return 0;
        unsigned a = loss + level + (tremolo ? am : 0);
        p &= 1023;
        switch (shape) {
        case 1:
            if (p >= 512)
                p = 0;
            break;
        case 2:
            p &= 511;
            break;
        case 3:
            p = p & 256 ? 0 : p & 255;
            break;
        case 4:
            p = p < 512 ? p * 2 : 0;
            break;
        case 5:
            p = p < 512 ? p * 2 & 511 : 0;
            break;
        case 6:
            return (p < 512 ? 1 : -1) * fm::volume(a * 4);
        case 7:
            return (p < 512 ? 1 : -1) * fm::volume(a * 4 + 8 * (p < 512 ? p : 1023 - p));
        }
        return fm::wave(p, a);
    }
    int play(int modulation, unsigned am) const { return output((phase >> 10) + modulation, am); }
};

struct Voice {
    Operator first, second;
    int last = 0, older = 0;
    unsigned number = 0, octave = 0, feedback = 0, pan = 0;
    bool add = false, key = false;
    int modulator(unsigned am) {
        int mod = feedback ? (last + older) >> (10 - feedback) : 0;
        older = last;
        return last = first.play(mod, am);
    }
};

struct Impl {
    uint16_t address = 0;
    unsigned model;
    uint8_t reg[512]{};
    Voice voices[18]{};
    unsigned clocks = 0, noise = 1, tick = 0, amTime = 0;
    int32_t left = 0, right = 0;
    unsigned timers[2]{}, status = 0;
    explicit Impl(unsigned m) : model(m) {}
    bool mode3() const { return model == PM_OPL3 && (reg[0x105] & 1); }
    void reset() { *this = Impl(model); }
    bool linked(unsigned n) const {
        unsigned i = n % 9;
        return i < 3 && mode3() && (reg[0x104] & (1 << (n / 9 * 3 + i)));
    }
    void refresh(unsigned n) {
        Voice &v = voices[n];
        unsigned local = n % 9, sel = (local >= 3 && local < 6 && linked(n - 3)) ? local - 3 : local;
        const uint8_t *r = reg + 256 * (n / 9);
        unsigned high = r[0xb0 + sel], route = r[0xc0 + local];
        v.number = r[0xa0 + sel] + ((high & 3) << 8);
        v.octave = (high >> 2) & 7;
        v.key = high & 32;
        v.feedback = (route >> 1) & 7;
        v.add = route & 1;
        v.pan = mode3() ? route >> 4 : 3;
        unsigned code = 2 * v.octave + ((v.number >> (reg[8] & 64 ? 8 : 9)) & 1);
        unsigned waves = mode3() ? 7 : (model == PM_OPL3 || (reg[1] & 32)) ? 3 : 0;
        auto slots = r + local / 3 * 8 + local % 3;
        v.first.setup(slots, v.number, v.octave, code, waves);
        v.second.setup(slots + 3, v.number, v.octave, code, waves);
    }
    unsigned period(unsigned timer) const { return (256 - reg[2 + timer]) * (timer ? 16 : 4); }
    void write(unsigned address, uint8_t value) {
        if (address >= 512 || (address >= 256 && model == PM_OPL2))
            return;
        if (!mode3() && address != 0x105)
            address &= 255;
        this->address = address;
        if (address == 4) {
            if (value & 128) {
                status = 0;
                return;
            }
            status &= ~value;
            for (unsigned i = 0; i < 2; ++i)
                if (!(value & (1 << i)))
                    timers[i] = 0;
                else if (!timers[i])
                    timers[i] = period(i);
        }
        reg[address] = value;
        unsigned a = address & 255, bank = address >= 256 ? 9 : 0;
        if (a < 32) {
            for (unsigned i = 0; i < (model == PM_OPL3 ? 18u : 9u); ++i)
                refresh(i);
        } else if (a >= 0xa0 && a < 0xe0) {
            if ((a & 15) >= 9)
                return;
            unsigned n = bank + (a & 15);
            refresh(n);
            if (linked(n))
                refresh(n + 3);
        } else if ((a & 7) < 6 && (a & 31) < 22)
            refresh(bank + ((a & 31) / 8) * 3 + (a & 7) % 3);
    }
    int melody(unsigned n, unsigned am) {
        auto &v = voices[n];
        int a = v.modulator(am);
        if (linked(n)) {
            auto &other = voices[n + 3];
            int b = v.second.play(v.add ? 0 : a >> 1, am);
            int c = other.first.play(other.add && !v.add ? 0 : b >> 1, am);
            int d = other.second.play(other.add && v.add ? 0 : c >> 1, am);
            return d + (v.add ? a : 0) + (other.add ? (v.add ? c : b) : 0);
        }
        bool mono = model == PM_OPL2;
        int mod = mono ? v.older : a;
        int carrier = v.second.play(v.add ? 0 : mod >> 1, am);
        return (carrier >> mono) + (v.add ? mod >> mono : 0);
    }
    int percussion(unsigned n, unsigned am) {
        Voice &v = voices[n];
        bool half = model == PM_OPL2;
        if (n == 6) {
            int mod = v.modulator(am);
            return 2 * (v.second.play(v.add ? 0 : mod >> 1, am) >> half);
        }
        unsigned hat = voices[7].first.phase >> 10, cym = voices[8].second.phase >> 10;
        bool side = ((hat >> 2 ^ hat >> 7) | (hat >> 3) | (cym >> 5 ^ cym >> 3)) & 1;
        bool bit = noise & (1 << 23);
        int a, b;
        if (n == 7) {
            unsigned p = (side ? 512 : 0) + (side == bit ? 208 : 52);
            a = v.first.output(p, am);
            b = v.second.output(((hat & 256) ? 512 : 256) ^ (bit ? 256 : 0), am);
        } else {
            a = v.first.play(0, am);
            b = v.second.output(side ? 768 : 256, am);
        }
        return 2 * ((a >> half) + (b >> half));
    }
    void sample(uint64_t muted, int32_t *l, int32_t *r) {
        bool csm = false;
        for (unsigned i = 0; i < 2; ++i)
            if (timers[i] && !--timers[i]) {
                timers[i] = period(i);
                status |= (64 >> i) & ~reg[4];
                if (!i && model == PM_OPL2 && (reg[8] & 128))
                    csm = true;
            }
        unsigned depth = reg[0xbd];
        unsigned am = (amTime < 6720 ? amTime : 13503 - amTime) >> (depth & 128 ? 7 : 9);
        if (++amTime == 13440)
            amTime = 0;
        int pm = (std::abs(int((tick >> 10) & 7) - 4) - 2) * (depth & 64 ? 4 : 2);
        noise = 2 * noise + (((noise >> 22) ^ (noise >> 8) ^ (noise >> 7) ^ noise) & 1);
        ++tick;
        int lanes[4] = {};
        unsigned count = mode3() ? 18 : 9;
        for (unsigned n = 0; n < count; ++n) {
            Voice &v = voices[n];
            bool a = v.key || csm, b = a;
            if ((depth & 32) && n >= 6 && n <= 8) {
                static constexpr unsigned triggers[3][2] = {{16, 16}, {1, 8}, {4, 2}};
                a |= (depth & triggers[n - 6][0]) != 0;
                b |= (depth & triggers[n - 6][1]) != 0;
            }
            // The vibrato adder wraps at twelve bits before octave scaling.
            unsigned pitch = (4 * v.number + (pm * int(v.number >> 7) >> 1)) & 4095;
            int delta = int((pitch << v.octave) >> 2) - int(v.number << v.octave);
            v.first.clock(a, tick, delta);
            v.second.clock(b, tick, delta);
        }
        for (unsigned n = 0; n < count; ++n) {
            if (n >= 3 && linked(n - 3))
                continue;
            int out = (depth & 32) && n >= 6 && n <= 8 ? percussion(n, am) : melody(n, am);
            if (!(muted & (1u << n)))
                for (int j = 0; j < 4; j++)
                    if (voices[n].pan & (1 << j))
                        lanes[j] += out;
        }
        if (model == PM_OPL2) {
            int x = sat(lanes[0]);
            unsigned mag = x < 0 ? ~x : x;
            for (unsigned bit = 1; mag >= 512; bit *= 2, mag >>= 1)
                x &= ~int(bit);
            *l = *r = x;
        } else {
            *l = (sat(lanes[0]) + sat(lanes[2])) / 2;
            *r = (sat(lanes[1]) + sat(lanes[3])) / 2;
        }
    }
};
static Impl *core(void *s) { return s ? static_cast<Impl *>(static_cast<PMOplState *>(s)->impl) : nullptr; }
static const Impl *core(const void *s) {
    return s ? static_cast<const Impl *>(static_cast<const PMOplState *>(s)->impl) : nullptr;
}
static uint64_t paired(const PMOplState *p) {
    static const uint8_t lo[] = {0, 1, 2, 9, 10, 11}, hi[] = {3, 4, 5, 12, 13, 14};
    uint64_t m = p->mute_mask;
    if (p->model == PM_OPL3 && p->opl3_enabled)
        for (unsigned i = 0; i < 6; i++)
            if ((p->four_op & (1u << i)) && (m & ((UINT64_C(1) << lo[i]) | (UINT64_C(1) << hi[i]))))
                m |= (UINT64_C(1) << lo[i]) | (UINT64_C(1) << hi[i]);
    return m;
}
static void reset(void *s) {
    PMOplState *p = static_cast<PMOplState *>(s);
    if (Impl *x = core(s)) {
        x->reset();
        p->mute_mask = 0;
        p->four_op = p->opl3_enabled = 0;
    }
}
static void write(void *s, uint16_t a, uint8_t v) {
    PMOplState *p = static_cast<PMOplState *>(s);
    if (!p)
        return;
    if (a == 0x104 && p->model == PM_OPL3 && p->opl3_enabled)
        p->four_op = v & 63;
    if (a == 0x105 && p->model == PM_OPL3)
        p->opl3_enabled = v & 1;
    if (Impl *x = core(s))
        x->write(a, v);
}
static void mute(void *s, uint64_t m) {
    PMOplState *p = static_cast<PMOplState *>(s);
    if (p)
        p->mute_mask = m & (p->model == PM_OPL3 ? 0x3ffffu : 0x1ffu);
}
static void step(void *s, uint32_t cycles, int32_t *l, int32_t *r) {
    PMOplState *p = static_cast<PMOplState *>(s);
    Impl *x = core(s);
    if (!l || !r)
        return;
    if (!p || !x) {
        *l = *r = 0;
        return;
    }
    if (!cycles) {
        *l = x->left;
        *r = x->right;
        return;
    }
    int64_t a = 0, b = 0;
    uint32_t whole = cycles, period = p->model == PM_OPL3 ? OPL3_SAMPLE_CLOCKS : OPL2_SAMPLE_CLOCKS;
    while (cycles) {
        uint32_t k = period - x->clocks;
        if (k > cycles)
            k = cycles;
        a += (int64_t)x->left * k;
        b += (int64_t)x->right * k;
        x->clocks += k;
        cycles -= k;
        if (x->clocks == period) {
            x->clocks = 0;
            x->sample(paired(p), &x->left, &x->right);
        }
    }
    *l = (int32_t)(a / whole);
    *r = (int32_t)(b / whole);
}
} // namespace
extern "C" {
const PMChipBackend pm_opl_backend = {
    {PM_CHIP_API_VERSION, sizeof(PMOplState),
     PM_CHIP_CAP_STEREO | PM_CHIP_CAP_VOICE_MASK | PM_CHIP_CAP_REGISTER_TRACE, "opl2-opl3"},
    reset,
    write,
    mute,
    step};
int pm_opl_construct(void *s, unsigned m) {
    PMOplState *p = static_cast<PMOplState *>(s);
    if (!p || p->impl || (m != PM_OPL2 && m != PM_OPL3))
        return 0;
    try {
        p->impl = new Impl(m);
        p->model = (uint16_t)m;
        p->mute_mask = 0;
        p->four_op = p->opl3_enabled = 0;
        return 1;
    } catch (...) {
        p->impl = nullptr;
        return 0;
    }
}
void pm_opl_destroy(void *s) {
    PMOplState *p = static_cast<PMOplState *>(s);
    if (!p)
        return;
    delete core(s);
    p->impl = nullptr;
    p->model = 0;
    p->mute_mask = 0;
    p->four_op = p->opl3_enabled = 0;
}
void pm_opl_write_port(void *state, unsigned port, uint8_t value) {
    auto *x = core(state);
    if (!x || port > 3)
        return;
    if (port >= 2 && x->model == PM_OPL2)
        return;
    if (port & 1)
        write(state, x->address, value);
    else
        x->address = value + (port && (x->mode3() || value == 5) ? 256 : 0);
}
uint8_t pm_opl_read(const void *s, uint16_t a) {
    auto *x = core(s);
    if (!x)
        return 0;
    if (a & 3)
        return 0xff;
    return (x->model == PM_OPL2 ? 6 : 0) | (x->status ? 128 : 0) | x->status;
}
int pm_opl_copy(PMOplState *dst, const PMOplState *src) {
    if (!dst || !src || !dst->impl || !src->impl)
        return 0;
    if (dst->model != src->model)
        return 0;
    dst->four_op = src->four_op;
    dst->opl3_enabled = src->opl3_enabled;
    dst->mute_mask = src->mute_mask;
    *static_cast<Impl *>(dst->impl) = *static_cast<const Impl *>(src->impl);
    return 1;
}
size_t pm_opl_heap_bytes(unsigned m) { return (m == PM_OPL2 || m == PM_OPL3) ? sizeof(Impl) : 0; }
}
