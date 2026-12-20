#include <assert.h>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <stdint.h>
#include <string.h>

#include "native/chips/pm_chip.h"
#include "native/chips/ym2612/ym2612.h"

enum { SAMPLE_CLOCKS = 144 };

static void put(PMYM2612State *state, unsigned address, unsigned value) {
    pm_ym2612_backend.write(state, (uint16_t)address, (uint8_t)value);
}

static void program(PMYM2612State *state, unsigned channel, unsigned algorithm,
                    unsigned pan) {
    static const unsigned slot[4] = { 0, 4, 8, 12 };
    unsigned bank = channel >= 3 ? 0x100 : 0;
    unsigned ch = channel % 3;
    unsigned n;
    for (n = 0; n != 4; ++n) {
        put(state, bank + 0x30 + slot[n] + ch, 0x01);
        put(state, bank + 0x40 + slot[n] + ch, n == 0 ? 0x18 : 0x00);
        put(state, bank + 0x50 + slot[n] + ch, 0x1f);
        put(state, bank + 0x60 + slot[n] + ch, 0x0f);
        put(state, bank + 0x70 + slot[n] + ch, 0x00);
        put(state, bank + 0x80 + slot[n] + ch, 0x0f);
    }
    put(state, bank + 0xa4 + ch, 0x22);
    put(state, bank + 0xa0 + ch, 0x56);
    put(state, bank + 0xb0 + ch, (algorithm & 7) | 0x38);
    put(state, bank + 0xb4 + ch, pan);
    put(state, 0x28, 0xf0 | ch | (channel >= 3 ? 4 : 0));
}

static void frame(PMYM2612State *state, int32_t *left, int32_t *right) {
    pm_ym2612_backend.step(state, SAMPLE_CLOCKS, left, right);
}

static uint32_t sound(PMYM2612State *state, unsigned samples) {
    uint32_t hash = 2166136261u;
    int32_t left, right;
    unsigned n;
    for (n = 0; n != samples; ++n) {
        frame(state, &left, &right);
        hash = (hash ^ (uint32_t)left) * 16777619u;
        hash = (hash ^ (uint32_t)right) * 16777619u;
    }
    return hash;
}

static void reset_and_program(PMYM2612State *state, unsigned algorithm) {
    int32_t left, right;
    pm_ym2612_backend.reset(state);
    program(state, 0, algorithm, 0xc0);
    frame(state, &left, &right);
}

static void test_algorithms_lifecycle(void) {
    PMYM2612State state = {};
    uint32_t hashes[8];
    unsigned n, different = 0;
    assert(pm_ym2612_backend.info.state_size == sizeof(state));
    assert(pm_ym2612_construct(&state));
    assert(!pm_ym2612_construct(&state));
    for (n = 0; n != 8; ++n) {
        reset_and_program(&state, n);
        hashes[n] = sound(&state, 256);
        if (n && hashes[n] != hashes[0]) different = 1;
    }
    assert(different);
    pm_ym2612_destroy(&state);
    pm_ym2612_destroy(&state);
}

/* Isolate operator 4. At block 4 and FNUM 598 the phase completes
   74.75 periods in 16384 native samples. TL 8 attenuates by 6 dB. */
static int carrier_peak(unsigned tl, unsigned multiple) {
    PMYM2612State state = {};
    assert(pm_ym2612_construct(&state));
    program(&state, 0, 7, 0xc0);
    put(&state, 0xb0, 7);
    for (unsigned i = 0; i < 3; ++i) put(&state, 0x40 + 4*i, 127);
    put(&state, 0x4c, tl);
    put(&state, 0x3c, multiple);
    int32_t l, r, prev = 0, peak = 0;
    int cycles = 0;
    for (int i = 0; i < 16384; ++i) {
        frame(&state, &l, &r);
        assert(l == r);
        if (l > peak) peak = l;
        cycles += prev <= 0 && l > 0;
        prev = l;
    }
    assert(std::abs(cycles - 74.75 * multiple) < 1.1);
    put(&state, 0x28, 0);
    sound(&state, 16384);
    frame(&state, &l, &r);
    assert(std::abs(l) < peak/50);
    pm_ym2612_destroy(&state);
    return peak;
}

static void test_carrier() {
    int loud = carrier_peak(0, 1), soft = carrier_peak(8, 2);
    assert(loud > 4000 && loud < 6000);
    assert(soft > loud * 0.47 && soft < loud * 0.54);
}

static void test_modulation_sidebands_and_retrigger(void) {
    PMYM2612State state = {};
    int32_t samples[512], left, right;
    double largest = 0;
    unsigned n, peaks = 0;
    assert(pm_ym2612_construct(&state));
    reset_and_program(&state, 0);
    /* Operator 2 modulates the chain at a distinct multiple. */
    put(&state, 0x34, 0x0f);
    (void)sound(&state, 256);
    for (n = 0; n != 512; ++n) { frame(&state, &left, &right); samples[n] = left; }
    for (unsigned bin = 1; bin != 96; ++bin) {
        double real = 0, imaginary = 0, magnitude;
        for (n = 0; n != 512; ++n) {
            double angle = 6.283185307179586 * bin * n / 512;
            real += samples[n] * std::cos(angle);
            imaginary += samples[n] * std::sin(angle);
        }
        magnitude = real * real + imaginary * imaginary;
        if (magnitude > largest) largest = magnitude;
    }
    for (unsigned bin = 1; bin != 96; ++bin) {
        double real = 0, imaginary = 0;
        for (n = 0; n != 512; ++n) {
            double angle = 6.283185307179586 * bin * n / 512;
            real += samples[n] * std::cos(angle);
            imaginary += samples[n] * std::sin(angle);
        }
        if (real * real + imaginary * imaginary > largest / 8) ++peaks;
    }
    assert(peaks >= 3);
    put(&state, 0x28, 0x00);
    frame(&state, &left, &right);       /* output before the next 144-clock hold */
    frame(&state, &left, &right);       /* release is now observable */
    put(&state, 0x28, 0xf0);
    frame(&state, &left, &right);
    frame(&state, &left, &right);       /* re-attack is observable within 144 clocks */
    assert(left || right);
    pm_ym2612_destroy(&state);
}

static void test_pan_mute_dac_ch3(void) {
    PMYM2612State state = {};
    int32_t left, right;
    uint32_t normal, special, dac_low, dac_high;
    assert(pm_ym2612_construct(&state));
    reset_and_program(&state, 7);
    (void)sound(&state, 64);
    put(&state, 0xb4, 0x80);
    frame(&state, &left, &right);
    frame(&state, &left, &right);
    assert(left != 0 && right == 0);
    pm_ym2612_backend.set_mute(&state, 1);
    frame(&state, &left, &right);
    frame(&state, &left, &right);
    assert(left == 0 && right == 0);
    pm_ym2612_backend.set_mute(&state, 0);
    pm_ym2612_backend.reset(&state);
    program(&state, 2, 3, 0xc0);
    frame(&state, &left, &right);
    normal = sound(&state, 128);
    pm_ym2612_backend.reset(&state);
    put(&state, 0x27, 0x40);
    program(&state, 2, 3, 0xc0);
    put(&state, 0xac, 0x26); put(&state, 0xa8, 0x32);
    put(&state, 0xad, 0x25); put(&state, 0xa9, 0x48);
    put(&state, 0xae, 0x24); put(&state, 0xaa, 0x5d);
    frame(&state, &left, &right);
    special = sound(&state, 128);
    assert(special != normal);
    pm_ym2612_backend.reset(&state);
    put(&state, 0x1b6, 0xc0);
    put(&state, 0x2b, 0x80); put(&state, 0x2a, 0x20);
    frame(&state, &left, &right); dac_low = sound(&state, 32);
    put(&state, 0x2a, 0xe0); dac_high = sound(&state, 32);
    assert(dac_low != dac_high);
    pm_ym2612_destroy(&state);
}

static void test_blocks_and_all_mute(void) {
    PMYM2612State a = {}, b = {};
    PMChipBus first, second;
    PMChipWrite writes[] = {
        {0,0x22,8}, {0,0x30,1}, {0,0x40,0}, {0,0x50,31},
        {0,0x60,15}, {0,0x70,0}, {0,0x80,15}, {0,0xa0,0x56},
        {0,0xa4,0x22}, {0,0xb0,7}, {0,0xb4,0xc0}, {0,0x28,0xf0},
        {257,0x28,0}
    };
    int32_t whole_l[512], whole_r[512], split_l[512], split_r[512];
    unsigned at = 0;
    size_t next = 0;
    assert(pm_ym2612_construct(&a) && pm_ym2612_construct(&b));
    assert(pm_chip_bus_init(&first, &pm_ym2612_backend, &a, sizeof(a), 144000000u, 1000));
    assert(pm_chip_bus_init(&second, &pm_ym2612_backend, &b, sizeof(b), 144000000u, 1000));
    assert(pm_chip_bus_render(&first, whole_l, whole_r, 512, writes, 13));
    while (at < 512) {
        PMChipWrite local[13];
        unsigned count = 0, amount = at % 2 ? 17 : 31;
        if (amount > 512 - at) amount = 512 - at;
        while (next < 13 && writes[next].frame < at + amount) local[count++] = writes[next++];
        assert(pm_chip_bus_render(&second, split_l + at, split_r + at, amount, local, count));
        at += amount;
    }
    assert(!memcmp(whole_l, split_l, sizeof(whole_l)));
    assert(!memcmp(whole_r, split_r, sizeof(whole_r)));
    for (at = 0; at != 512 && !whole_l[at] && !whole_r[at]; ++at) { }
    assert(at != 512);
    pm_chip_bus_set_mute(&first, 0x3f);
    assert(pm_chip_bus_render(&first, whole_l, whole_r, 128, 0, 0));
    for (at = 0; at != 128; ++at) assert(!whole_l[at] && !whole_r[at]);
    pm_ym2612_destroy(&a);
    pm_ym2612_destroy(&b);
}

static void bench(void) {
    PMYM2612State state = {};
    int32_t left, right;
    auto start = std::chrono::steady_clock::now();
    assert(pm_ym2612_construct(&state));
    for (unsigned ch = 0; ch < 6; ++ch) program(&state, ch, ch, 0xc0);
    for (unsigned block = 0; block != 10000; ++block)
        for (unsigned frame_number = 0; frame_number != 128; ++frame_number)
            frame(&state, &left, &right);
    auto elapsed = std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::steady_clock::now() - start).count();
    std::printf("%lld\n", static_cast<long long>(elapsed));
    pm_ym2612_destroy(&state);
}

static void test_checkpoint_and_timer() {
    PMYM2612State a = {}, b = {};
    assert(!pm_ym2612_copy(&a, &b));
    assert(pm_ym2612_construct(&a) && pm_ym2612_construct(&b));
    program(&a, 0, 2, 0xc0);
    pm_ym2612_write_port(&a, 0, 0x24);
    pm_ym2612_write_port(&a, 1, 255);
    put(&a, 0x25, 3);
    put(&a, 0x27, 5);
    int32_t l, r;
    pm_ym2612_backend.step(&a, 143, &l, &r);
    assert((pm_ym2612_read(&a, 0) & 1) == 0);
    pm_ym2612_backend.step(&a, 38, &l, &r);
    assert(pm_ym2612_read(&a, 0) & 1);
    put(&a, 0x27, 16);
    assert(!(pm_ym2612_read(&a, 0) & 1));
    assert(pm_ym2612_copy(&b, &a));
    uint32_t expected = sound(&a, 512);
    pm_ym2612_destroy(&a);
    assert(sound(&b, 512) == expected);
    pm_ym2612_destroy(&b);
}

int main(int argc, char **argv) {
    if (argc == 2 && !strcmp(argv[1], "--bench")) { bench(); return 0; }
    test_checkpoint_and_timer();
    test_algorithms_lifecycle();
    test_carrier();
    test_modulation_sidebands_and_retrigger();
    test_pan_mute_dac_ch3();
    test_blocks_and_all_mute();
    return 0;
}
