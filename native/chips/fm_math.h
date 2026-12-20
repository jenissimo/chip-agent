#ifndef CHIPAGENT_FM_MATH_H
#define CHIPAGENT_FM_MATH_H

#include <cstdint>

namespace fm {
// Build the two ROMs at compile time. Each attenuation unit represents
// 1/256 octave. Sample the positive quarter sine at phase-bin centres.
struct Tables {
    uint16_t loss[256]{};
    uint16_t power[256]{};
    constexpr Tables() {
        constexpr double unit = 1.0027112750502025; // 2^(1/256)
        double amplitude = 2048;
        for (int i = 0; i < 256; ++i) {
            amplitude /= unit;
            power[i] = 4 * int(amplitude + 0.5);
        }
        // Quantize -256 log2(sin(x)) by walking the half-step thresholds.
        int level = 0;
        double boundary = 0.9986471128909702; // 2^(-1/512)
        for (int i = 255; i >= 0; --i) {
            double x = (i + 0.5) * (3.141592653589793 / 512.0);
            double term = x, sine = x;
            for (int k = 2; k <= 18; k += 2) {
                term *= -x * x / (k * (k + 1));
                sine += term;
            }
            while (sine < boundary) {
                ++level;
                boundary /= unit;
            }
            loss[i] = level;
        }
    }
};
inline constexpr Tables rom{};

inline int volume(unsigned loss) { return loss >= 13 * 256 ? 0 : rom.power[loss & 255] >> (loss >> 8); }

inline int wave(unsigned phase, unsigned attenuation) {
    unsigned index = (phase & 256 ? ~phase : phase) & 255;
    int value = volume(rom.loss[index] + 4 * attenuation);
    return phase & 512 ? -value : value;
}

// Rates below 48 divide the envelope clock. Higher rates double the
// step every four levels. The low bits interleave adjacent step sizes.
inline unsigned increment(unsigned rate, unsigned tick) {
    if (rate < 2)
        return 0;
    if (rate >= 60)
        return 8;
    unsigned group = rate / 4;
    unsigned sub = rate & 3;
    if (group <= 11) {
        unsigned shift = 11 - group;
        if (tick & ((1u << shift) - 1))
            return 0;
        tick >>= shift;
        if (tick & 1)
            return 1;
        if (rate < 6)
            return 0;
        if (rate < 8)
            sub = 2;
        if (sub == 1)
            return (tick & 7) == 4;
        if (sub == 2)
            return (tick & 2) != 0;
        return sub == 3 && (tick & 7) != 0;
    }
    unsigned base = 1u << (group - 12);
    unsigned slot = ((tick & 1) << 1) | ((tick >> 1) & 1);
    return slot + sub >= 4 ? base * 2 : base;
}
} // namespace fm
#endif
