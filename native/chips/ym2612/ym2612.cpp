// Six-channel OPN2. Register writes cache patch parameters. Each native
// sample advances all four operators even when its output is disconnected.
#include "ym2612.h"
#include "../fm_math.h"
#include <algorithm>
#include <new>

namespace {
constexpr unsigned CLOCKS = 144;
static int detune(unsigned mode, unsigned key) {
    // DT2 and DT3 apply key offsets of 8 and 12 steps above DT1.
    unsigned strength = mode & 3;
    if (!strength)
        return 0;
    key = std::min(28u, key) + (strength == 1 ? 4 : strength == 2 ? 12 : 16);
    constexpr unsigned pitch[] = {16, 17, 19, 20, 22, 24, 26, 29};
    int d = pitch[key & 7] >> (5 - (key >> 3));
    return (mode & 4) ? -d : d;
}
static int vibrato(unsigned sensitivity, unsigned raw, unsigned f) {
    unsigned i = (raw >> 2) & 7;
    if (raw & 32)
        i = 7 - i;
    unsigned amount = 0;
    switch (sensitivity) {
    case 0:
        return 0;
    case 1:
        amount = i >= 4;
        break;
    case 2:
        amount = i / 3;
        break;
    case 3:
        amount = i / 2;
        break;
    case 4:
        amount = i >= 7 ? 4 : i >= 6 ? 3 : i >= 3 ? 2 : i >= 2;
        break;
    default:
        amount = i >= 6 ? i - 1 : i >= 4 ? 4 : i >= 2 ? i : 0;
    }
    unsigned k = f >> 4;
    int delta = ((amount & 4 ? k : 0) + (amount & 2 ? k >> 1 : 0) + (amount & 1 ? k >> 2 : 0));
    delta = (delta << (sensitivity > 5 ? sensitivity - 5 : 0)) >> 2;
    return raw & 64 ? -delta : delta;
}

struct Operator {
    enum Stage { attack, decay, sustain, release };
    Stage stage = release;
    unsigned phase = 0, loss = 1023, level = 0, limit = 0, rates[4]{};
    unsigned fnum = 0, octave = 0, ratio = 1, ssg = 0;
    int offset = 0;
    bool am = false, gate = false, flip = false;
    void configure(const uint8_t *params, unsigned pitch) {
        fnum = pitch & 2047;
        octave = pitch >> 11;
        unsigned top = fnum >> 7;
        unsigned key = octave * 4 + 2 * (top >= 8) + (top == 7 || top >= 9);
        offset = detune(params[0x30] >> 4, key);
        ratio = std::max(1, 2 * (params[0x30] & 15));
        level = 8 * (params[0x40] & 127);
        unsigned scale = key >> (3 - (params[0x50] >> 6));
        auto rate = [scale](unsigned r) { return r ? std::min(63u, r + scale) : 0u; };
        rates[attack] = rate(2 * (params[0x50] & 31));
        rates[decay] = rate(2 * (params[0x60] & 31));
        rates[sustain] = rate(2 * (params[0x70] & 31));
        rates[release] = rate(4 * (params[0x80] & 15) + 2);
        am = params[0x60] & 128;
        limit = (params[0x80] >= 240 ? 31 : params[0x80] >> 4) * 32;
        ssg = params[0x90] & 15;
    }
    void start() {
        stage = attack;
        if (rates[attack] >= 62)
            loss = 0;
    }
    void envelope(bool on, unsigned tick) {
        if (gate != on) {
            gate = on;
            if (on) {
                phase = 0;
                flip = (ssg & 12) == 12;
                start();
            } else {
                if (flip)
                    loss = (512 - loss) & 1023;
                flip = false;
                stage = release;
            }
        }
        if (ssg < 8)
            flip = false;
        else if (loss >= 512) {
            if (ssg & 1) {
                flip = (ssg == 11 || ssg == 13);
                if (stage != attack)
                    loss = flip ? 512 : 1023;
            } else {
                if (ssg & 2)
                    flip = !flip;
                else
                    phase = 0;
                if (stage == decay || stage == sustain)
                    start();
            }
            if (stage == release)
                loss = 1023;
        }
        if (!tick)
            return;
        if (stage == attack && !loss)
            stage = decay;
        if (stage == decay && loss >= limit)
            stage = sustain;
        unsigned rate = rates[stage], amount = fm::increment(rate, tick);
        if (stage == attack) {
            if (rate < 62)
                loss -= ((loss + 1) * amount + 15) / 16;
        } else if (ssg < 8)
            loss = std::min(1023u, loss + amount);
        else if (loss < 512)
            loss += 4 * amount;
    }
    int render(int mod, unsigned lfo, unsigned pms, unsigned tremolo) {
        unsigned pitch = (2 * fnum + (pms ? vibrato(pms, lfo, fnum) : 0)) & 4095;
        unsigned step = (((pitch << octave) >> 2) + offset) & 131071;
        phase += (step * ratio) >> 1;
        if (loss > 896)
            return 0;
        unsigned attenuation = flip ? (512 - loss) & 1023 : loss;
        return fm::wave((phase >> 10) + mod, attenuation + level + (am ? tremolo : 0));
    }
};

struct Channel {
    Operator op[4];
    unsigned keys = 0, feedback = 0, algorithm = 0, pan = 3, pms = 0, ams = 0;
    int history = 0, older = 0;
    int output(unsigned lfo) {
        unsigned triangle = (lfo & 64) ? lfo & 63 : 63 - (lfo & 63);
        unsigned depth = (triangle * 2) >> ((1u << (3 - ams)) - 1);
        auto play = [&](unsigned n, int input) { return op[n].render(input, lfo, pms, depth); };
        int a = play(0, feedback ? (history + older) >> (10 - feedback) : 0);
        older = history;
        history = a;
        unsigned alg = algorithm;
        int b = play(1, alg == 1 || alg == 2 || alg == 7 ? 0 : a >> 1);
        int c = play(2, (alg == 1 ? a + b : alg == 0 || alg == 2 ? b : alg == 5 ? a : 0) >> 1);
        int d = play(3, (alg == 2 ? a + c : alg == 3 ? b + c : alg < 5 ? c : alg == 5 ? a : 0) >> 1);
        int out = d >> 5;
        auto mix = [&](int x) { out = std::clamp(out + (x >> 5), -257, 256); };
        if (alg == 7)
            mix(a);
        if (alg >= 4)
            mix(b);
        if (alg >= 5)
            mix(c);
        return out;
    }
};

struct Core {
    uint16_t address = 0;
    Channel ch[6];
    uint8_t reg[512]{}, latch[2]{};
    unsigned at = 0, frames = 1, divider = 0, lfo = 0, timers[2]{}, status = 0, busy = 0;
    int32_t hold_l = 0, hold_r = 0;
    Core() {
        reg[0x2a] = 128;
        for (int bank : {0, 256})
            for (int i = 0; i < 3; ++i)
                reg[bank + 0xb4 + i] = 192;
    }
    void reset() {
        unsigned next = frames + 1;
        *this = Core();
        frames = next;
    }
    void update(unsigned n) {
        auto &v = ch[n];
        auto r = reg + 256 * (n / 3) + n % 3;
        v.feedback = (r[0xb0] >> 3) & 7;
        v.algorithm = r[0xb0] & 7;
        v.pan = r[0xb4] >> 6;
        v.pms = r[0xb4] & 7;
        v.ams = (r[0xb4] >> 4) & 3;
        for (unsigned i = 0; i < 4; ++i) {
            unsigned slot = (i % 2) * 8 + (i / 2) * 4;
            auto f = n == 2 && i < 3 && (reg[0x27] & 192) ? reg + 8 + (i + 1) % 3 : r;
            v.op[i].configure(r + slot, f[0xa0] + 256 * f[0xa4]);
        }
    }
    unsigned period(unsigned i) const {
        return i ? 16 * (256 - reg[0x26]) : 1024 - 4 * reg[0x24] - (reg[0x25] & 3);
    }
    void write(unsigned a, uint8_t v) {
        if (a >= 512)
            return;
        address = a;
        unsigned addr = a & 255;
        busy = 192;
        if (addr >= 0xa0 && addr < 0xb0) {
            if ((addr & 3) == 3)
                return;
            if (addr & 4) {
                latch[(addr >> 3) & 1] = v & 63;
                return;
            }
            reg[a + 4] = latch[(addr >> 3) & 1];
        }
        reg[a] = v;
        if (a == 0x27) {
            status &= ~((v >> 4) & 3);
            for (unsigned i = 0; i < 2; i++) {
                if (!(v & (1 << i)))
                    timers[i] = 0;
                else if (!timers[i])
                    timers[i] = period(i);
            }
            update(2);
        } else if (a == 0x28 && (v & 3) < 3) {
            unsigned n = (v & 3) + (v & 4 ? 3 : 0);
            ch[n].keys = v >> 4;
        } else if (addr >= 0x30 && addr < 0xb8 && (addr & 3) != 3) {
            update((addr & 0xf8) == 0xa8 ? 2 : 3 * (a >> 8) + (a & 3));
        }
    }
    void sample(unsigned muted) {
        bool csm = false;
        for (unsigned i = 0; i < 2; ++i)
            if (timers[i] && !--timers[i]) {
                timers[i] = period(i);
                if (reg[0x27] & (4 << i))
                    status |= 1 << i;
                if (!i && (reg[0x27] >> 6) == 2)
                    csm = true;
            }
        unsigned tick = (++frames % 3) ? 0 : frames / 3;
        static constexpr unsigned periods[] = {110, 79, 73, 69, 64, 46, 10, 7};
        if (!(reg[0x22] & 8))
            divider = lfo = 0;
        else if (++divider >= periods[reg[0x22] & 7]) {
            divider = 2;
            lfo = (lfo + 1) & 127;
        }
        int l = 0, r = 0;
        for (unsigned n = 0; n < 6; ++n) {
            Channel &v = ch[n];
            for (unsigned i = 0; i < 4; ++i)
                v.op[i].envelope((v.keys & (1 << i)) || (csm && n == 2), tick);
            int x = v.output(lfo);
            if (n == 5 && (reg[0x2b] & 128))
                x = (int(reg[0x2a]) - 128) * 2 + ((reg[0x2c] >> 3) & 1);
            if (muted & (1 << n))
                continue;
            if (x < 0)
                x -= 7;
            if (v.pan & 2)
                l += x;
            if (v.pan & 1)
                r += x;
        }
        hold_l = std::clamp(l * 8192 / 390, -32768, 32767);
        hold_r = std::clamp(r * 8192 / 390, -32768, 32767);
    }
};
static Core *core(void *s) {
    return s ? static_cast<Core *>(static_cast<PMYM2612State *>(s)->impl) : nullptr;
}
static void reset(void *s) {
    if (auto *x = core(s)) {
        x->reset();
        static_cast<PMYM2612State *>(s)->mute_mask = 0;
    }
}
static void write(void *s, uint16_t a, uint8_t v) {
    if (auto *x = core(s))
        x->write(a, v);
}
static void mute(void *s, uint64_t m) {
    if (s)
        static_cast<PMYM2612State *>(s)->mute_mask = m & 63;
}
static void step(void *s, uint32_t n, int32_t *l, int32_t *r) {
    auto *x = core(s);
    if (!l || !r)
        return;
    if (!x) {
        *l = *r = 0;
        return;
    }
    auto m = static_cast<PMYM2612State *>(s)->mute_mask;
    if (!n) {
        *l = m == 63 ? 0 : x->hold_l;
        *r = m == 63 ? 0 : x->hold_r;
        return;
    }
    x->busy -= std::min(x->busy, n);
    int64_t a = 0, b = 0;
    uint32_t all = n;
    while (n) {
        uint32_t k = CLOCKS - x->at;
        if (k > n)
            k = n;
        a += (int64_t)x->hold_l * k;
        b += (int64_t)x->hold_r * k;
        x->at += k;
        n -= k;
        if (x->at == CLOCKS) {
            x->at = 0;
            x->sample(m);
        }
    }
    *l = m == 63 ? 0 : a / all;
    *r = m == 63 ? 0 : b / all;
}
} // namespace
extern "C" {
const PMChipBackend pm_ym2612_backend = {
    {PM_CHIP_API_VERSION, sizeof(PMYM2612State),
     PM_CHIP_CAP_STEREO | PM_CHIP_CAP_VOICE_MASK | PM_CHIP_CAP_REGISTER_TRACE, "ym2612"},
    reset,
    write,
    mute,
    step};
int pm_ym2612_construct(void *s) {
    auto *y = static_cast<PMYM2612State *>(s);
    if (!y || y->impl)
        return 0;
    try {
        y->impl = new Core;
        y->mute_mask = 0;
        return 1;
    } catch (...) {
        return 0;
    }
}
void pm_ym2612_destroy(void *s) {
    auto *y = static_cast<PMYM2612State *>(s);
    if (y) {
        delete core(s);
        y->impl = nullptr;
        y->mute_mask = 0;
    }
}
void pm_ym2612_write_port(void *state, unsigned port, uint8_t value) {
    auto *x = core(state);
    if (!x || port > 3)
        return;
    if (!(port & 1))
        x->address = value + (port ? 256 : 0);
    else if (port == 1 || (x->address & 255) >= 0x30)
        x->write(x->address, value);
}
uint8_t pm_ym2612_read(const void *state, uint16_t port) {
    if (!state || (port & 3))
        return 0;
    auto x = static_cast<const Core *>(static_cast<const PMYM2612State *>(state)->impl);
    return x ? x->status | (x->busy ? 128 : 0) : 0;
}
int pm_ym2612_copy(PMYM2612State *dst, const PMYM2612State *src) {
    if (!dst || !src || !dst->impl || !src->impl)
        return 0;
    dst->mute_mask = src->mute_mask;
    *static_cast<Core *>(dst->impl) = *static_cast<const Core *>(src->impl);
    return 1;
}
size_t pm_ym2612_heap_bytes(void) { return sizeof(Core); }
}
