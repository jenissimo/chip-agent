#include <assert.h>
#include <stdint.h>
#include <string.h>
#include <stdio.h>

#include "native/chips/psg/psg.h"

static void put(PSGState *psg, uint8_t value) {
    pm_psg_backend.write(psg, PM_PSG_DATA_ADDRESS, value);
}

static int32_t step(PSGState *psg, uint32_t clocks) {
    int32_t left, right;
    pm_psg_backend.step(psg, clocks, &left, &right);
    assert(left == right);
    return left;
}

static void test_tone_latch_and_periods(void) {
    PSGState psg;
    pm_psg_backend.reset(&psg);
    assert(psg.latch == 3);
    assert(psg.volume[0] == 15 && psg.volume[3] == 15);
    assert(!step(&psg, 173));
    pm_psg_backend.reset(&psg);
    put(&psg, 0x81);             /* tone 0, low divisor nibble */
    put(&psg, 0x00);             /* continuation, high six bits */
    put(&psg, 0x90);             /* tone 0, volume 0 */
    assert(psg.tone_period[0] == 1 && psg.tone_count[0] == 1);
    assert(!step(&psg, 16));
    assert(step(&psg, 16) == -8191);
    put(&psg, 0x80); put(&psg, 0x00); /* Sega zero is the fastest divisor. */
    assert(psg.tone_period[0] == 0 && psg.tone_count[0] == 1);
    assert(!step(&psg, 16));
    assert(step(&psg, 16) == -8191);
}

static void test_volume_and_mute(void) {
    PSGState psg;
    int32_t loud, quiet;
    pm_psg_backend.reset(&psg);
    put(&psg, 0x82); put(&psg, 0x00); put(&psg, 0x90);
    assert(!step(&psg, 32));
    loud = step(&psg, 1);
    put(&psg, 0x91);
    quiet = step(&psg, 1);
    assert(loud == -8191 && quiet == -6507);
    assert(step(&psg, 0) == (psg.tone_output[0] ? -6507 : 0));
    pm_psg_backend.set_mute(&psg, 1);
    { uint8_t before = psg.tone_output[0];
    assert(!step(&psg, 32));
    assert(psg.tone_output[0] != before); }
    pm_psg_backend.set_mute(&psg, 0);
    /* Muting does not stop the divider or tone phase. */
    assert(step(&psg, 1) == (psg.tone_output[0] ? -6507 : 0));
    put(&psg, 0x9f);
    assert(!step(&psg, 1024));
}

static void test_noise_and_reproducibility(void) {
    PSGState white, periodic, reset;
    int32_t a, b;
    unsigned i, changed = 0;
    pm_psg_backend.reset(&white);
    pm_psg_backend.reset(&periodic);
    pm_psg_backend.reset(&reset);
    put(&white, 0xe4); assert(white.noise_count == 32); put(&white, 0xf0);  /* white, rate 0 */
    put(&periodic, 0xe0); put(&periodic, 0xf0);
    put(&reset, 0xe4); put(&reset, 0xf0);
    for (i = 0; i != 1024; ++i) {
        a = step(&white, 16);
        b = step(&reset, 16);
        assert(a == b);
        if (step(&periodic, 16) != a) changed = 1;
    }
    assert(changed);
    put(&white, 0xe7); /* rate follows tone 2 */
    put(&white, 0xc3); assert(white.noise_count == 6); put(&white, 0x00);
    assert(white.noise_count == 6);
}

static void full_load(void) {
    PSGState psg;
    int32_t left, right;
    unsigned frame;
    pm_psg_backend.reset(&psg);
    put(&psg, 0x81); put(&psg, 0x01); put(&psg, 0x90);
    put(&psg, 0xa3); put(&psg, 0x00); put(&psg, 0xb2);
    put(&psg, 0xc7); put(&psg, 0x00); put(&psg, 0xd4);
    put(&psg, 0xe7); put(&psg, 0xf0);
    for (frame = 0; frame != 256000u; ++frame) pm_psg_backend.step(&psg, 75, &left, &right);
    assert(left == right);
}

int main(int argc, char **argv) {
    (void)argv;
    assert(sizeof(PSGState) <= 40);
    if (argc == 2) { full_load(); return 0; }
    test_tone_latch_and_periods();
    test_volume_and_mute();
    test_noise_and_reproducibility();
    return 0;
}
