#include <assert.h>
#include <stdint.h>
#include <string.h>
#include <stdlib.h>
#include <stdio.h>
#include <time.h>

#include "native/chips/pm_chip.h"
#include "native/chips/opl/opl.h"

static void put(PMOplState *state, uint16_t address, uint8_t value) {
    pm_opl_backend.write(state, address, value);
}
static int32_t step(PMOplState *state, uint32_t clocks) {
    int32_t left, right;
    pm_opl_backend.step(state, clocks, &left, &right);
    return left + right;
}
static void voice(PMOplState *state, unsigned channel, unsigned bank, unsigned pan) {
    static const uint8_t modulator[] = {0,1,2,8,9,10,16,17,18};
    static const uint8_t carrier[] = {3,4,5,11,12,13,19,20,21};
    uint16_t base = (uint16_t)(bank * 0x100);
    unsigned i;
    for (i = 0; i != 2; ++i) {
        unsigned op = i ? carrier[channel] : modulator[channel];
        put(state, base + 0x20 + op, 0x01);
        put(state, base + 0x40 + op, i ? 0x00 : 0x28);
        put(state, base + 0x60 + op, 0xf4);
        put(state, base + 0x80 + op, 0x64);
    }
    put(state, base + 0xa0 + channel, 0x98);
    put(state, base + 0xb0 + channel, 0x31);
    if (bank || pan) put(state, base + 0xc0 + channel, (uint8_t)(pan | 1));
}
static void start(PMOplState *state, unsigned model) {
    memset(state, 0, sizeof(*state));
    assert(pm_opl_construct(state, model));
    assert(pm_opl_backend.info.state_size == sizeof(*state));
}

static void test_opl2(void) {
    PMOplState a, b;
    int32_t whole[256], split[256];
    unsigned i;
    start(&a, PM_OPL2); start(&b, PM_OPL2);
    voice(&a, 0, 0, 0); voice(&b, 0, 0, 0);
    for (i = 0; i != 256; ++i) whole[i] = step(&a, 72);
    for (i = 0; i != 256; ++i) {
        int32_t l, r;
        pm_opl_backend.step(&b, 17, &l, &r);
        pm_opl_backend.step(&b, 55, &l, &r);
        split[i] = l + r;
    }
    assert(!memcmp(whole, split, sizeof(whole)));
    for (i = 0; i != 256 && !whole[i]; ++i) { }
    assert(i != 256);
    pm_opl_backend.set_mute(&a, 1);
    (void)step(&a, 72); /* Current hold has already been integrated. */
    assert(step(&a, 72) == 0);
    pm_opl_backend.set_mute(&a, 0);
    for (i = 0; i != 64 && step(&a, 72) == 0; ++i) { }
    assert(i != 64);
    put(&a, 0x120, 0xff); /* OPL2's inaccessible bank must be harmless. */
    assert(pm_opl_read(&a, 0) != 0);
    pm_opl_destroy(&a); pm_opl_destroy(&b);
}

static void test_opl3(void) {
    PMOplState state;
    PMChipBus bus;
    int32_t left[128], right[128];
    unsigned i, differs = 0;
    start(&state, PM_OPL3);
    assert(state.model == PM_OPL3);
    assert(pm_chip_bus_init(&bus, &pm_opl_backend, &state, sizeof(state),
                            PM_OPL3_CLOCK_MILLIHZ, 49716));
    /* Enable new mode then route one lower-bank channel to A. */
    put(&state, 0x105, 1);
    assert(state.opl3_enabled);
    voice(&state, 0, 0, 0x10);
    assert(pm_chip_bus_render(&bus, left, right, 128, 0, 0));
    for (i = 0; i != 128; ++i) if (left[i] && !right[i]) { differs = 1; break; }
    assert(differs);
    pm_chip_bus_reset(&bus); put(&state, 0x105, 1); voice(&state, 0, 1, 0x20);
    assert(pm_chip_bus_render(&bus, left, right, 128, 0, 0));
    differs = 0;
    for (i = 0; i != 128; ++i) if (!left[i] && right[i]) { differs = 1; break; }
    assert(differs);
    pm_opl_backend.set_mute(&state, 0x200);
    assert(pm_chip_bus_render(&bus, left, right, 32, 0, 0));
    for (i = 1; i != 32; ++i) assert(!left[i] && !right[i]);
    /* Enable 4-op pair 0+3. Muting it must not spill into adjacent channel 1. */
    pm_chip_bus_reset(&bus); put(&state, 0x105, 1); put(&state, 0x104, 1);
    voice(&state, 1, 0, 0x10); pm_opl_backend.set_mute(&state, 1);
    assert(pm_chip_bus_render(&bus, left, right, 128, 0, 0));
    differs = 0;
    for (i = 0; i != 128; ++i) if (left[i]) { differs = 1; break; }
    assert(differs);
    pm_opl_destroy(&state);
}

static void test_rhythm_and_reset(void) {
    PMOplState state;
    start(&state, PM_OPL2);
    voice(&state, 6, 0, 0); voice(&state, 7, 0, 0); voice(&state, 8, 0, 0);
    put(&state, 0x01, 0x20); /* waveform select */
    put(&state, 0xbd, 0x3f); /* AM, vibrato and all rhythm keys */
    assert(step(&state, 72 * 64) != 0);
    pm_opl_backend.reset(&state);
    assert(step(&state, 72) == 0);
    pm_opl_destroy(&state);
}

/* A pure carrier at block 4, FNUM 408 completes exactly 102 cycles
   per 16384 samples. Hold the envelope and verify 6 dB attenuation. */
static int carrier_peak(unsigned model, unsigned tl, unsigned multiple) {
    PMOplState state;
    start(&state, model);
    const unsigned clocks = model == PM_OPL2 ? 72 : 288;
    if (model == PM_OPL3) put(&state, 0x105, 1);
    put(&state, 0xc0, 0x30);
    put(&state, 0x23, 0x20 | multiple);
    put(&state, 0x43, tl);
    put(&state, 0x63, 0xf0);
    put(&state, 0x83, 0x0f);
    put(&state, 0xa0, 0x98);
    put(&state, 0xb0, 0x31);
    int32_t l, r, prev = 0, peak = 0;
    int cycles = 0;
    for (int i = 0; i < 16384; ++i) {
        pm_opl_backend.step(&state, clocks, &l, &r);
        assert(l == r);
        if (l > peak) peak = l;
        cycles += prev <= 0 && l > 0;
        prev = l;
    }
    assert(abs(cycles - (int)(102 * multiple)) <= 1);
    put(&state, 0xb0, 0x11);
    step(&state, clocks * 16384);
    assert(abs(step(&state, clocks)) < peak/50);
    pm_opl_destroy(&state);
    return peak;
}

static void test_carrier(unsigned model) {
    int loud = carrier_peak(model, 0, 1), soft = carrier_peak(model, 8, 2);
    assert(loud > 3800 && loud < 4300);
    assert(soft > loud * 0.47 && soft < loud * 0.54);
}

static int benchmark(void) {
    PMOplState state;
    int32_t left, right;
    clock_t begun, finish;
    start(&state, PM_OPL3);
    put(&state, 0x105, 1);
    for (unsigned channel = 0; channel != 9; ++channel) voice(&state, channel, 0, 0x30);
    for (unsigned channel = 0; channel != 9; ++channel) voice(&state, channel, 1, 0xc0);
    for (unsigned bank = 0; bank <= 0x100; bank += 0x100)
        for (unsigned slot = 0; slot < 22; ++slot)
            if ((slot & 7) < 6) put(&state, bank + 0x60 + slot, 0xf0);
    begun = clock();
    for (unsigned block = 0; block != 10000; ++block)
        pm_opl_backend.step(&state, 288 * 128, &left, &right);
    finish = clock();
    printf("%lu\n", (unsigned long)((finish - begun) * 1000u / CLOCKS_PER_SEC));
    pm_opl_destroy(&state);
    return 0;
}

static void test_checkpoint_and_timer() {
    PMOplState a, b;
    start(&a, PM_OPL3);
    start(&b, PM_OPL2);
    assert(!pm_opl_copy(&a, &b));
    pm_opl_destroy(&b);
    start(&b, PM_OPL3);
    pm_opl_write_port(&a, 2, 5);
    pm_opl_write_port(&a, 3, 1);
    assert(a.opl3_enabled);
    voice(&a, 2, 1, 0x30);
    pm_opl_write_port(&a, 0, 2);
    pm_opl_write_port(&a, 1, 255);
    put(&a, 4, 1);
    step(&a, 4 * 288 - 1);
    assert(pm_opl_read(&a, 0) == 0);
    step(&a, 19);
    assert(pm_opl_read(&a, 0) == 0xc0);
    put(&a, 4, 128);
    assert(pm_opl_read(&a, 0) == 0);
    assert(pm_opl_copy(&b, &a));
    for (int i = 0; i < 512; ++i) assert(step(&a, 310) == step(&b, 310));
    pm_opl_destroy(&a);
    pm_opl_destroy(&b);
}

int main(int argc, char **argv) {
    if (argc == 2 && !strcmp(argv[1], "--bench")) return benchmark();
    test_checkpoint_and_timer();
    test_opl2();
    test_opl3();
    test_rhythm_and_reset();
    test_carrier(PM_OPL2);
    test_carrier(PM_OPL3);
    return 0;
}
