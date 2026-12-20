#include <assert.h>
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <time.h>

#include "native/chips/pm_chip.h"
#include "native/chips/sid/sid.h"

enum { RATE = 48000, SAMPLES = 12288 };

typedef PMChipWrite Event;
static int32_t left[SAMPLES], right[SAMPLES], split[SAMPLES];

static void init(PMChipBus *bus, SidState *sid, unsigned model, uint32_t clock) {
    assert(pm_chip_bus_init(bus, &pm_sid_backend, sid, sizeof(*sid), clock, RATE));
    pm_sid_configure(sid, model, clock);
}

/* The records stay absolute while the host's block boundary changes. */
static void render_events(PMChipBus *bus, int32_t *out, unsigned frames,
                          const Event *events, size_t count, unsigned block) {
    unsigned done = 0;
    size_t next = 0;
    while (done < frames) {
        unsigned n = block;
        size_t first = next;
        if (n > frames - done) n = frames - done;
        while (next < count && events[next].frame < bus->frame + n) {
            assert(events[next].frame >= bus->frame);
            ++next;
        }
        assert(pm_chip_bus_render(bus, out + done, right + done, n,
                                  events + first, next - first));
        done += n;
    }
    assert(next == count);
}

static size_t tone(Event *events, unsigned first, unsigned voice, uint16_t freq) {
    unsigned base = voice * 7u;
    events[0] = (Event){first, (uint16_t)(base + 0), (uint8_t)freq};
    events[1] = (Event){first, (uint16_t)(base + 1), (uint8_t)(freq >> 8)};
    events[2] = (Event){first, (uint16_t)(base + 5), 0x00};
    events[3] = (Event){first, (uint16_t)(base + 6), 0xf2};
    events[4] = (Event){first, (uint16_t)(base + 4), 0x11};
    events[5] = (Event){first, 24, 0x0f};
    return 6;
}

static unsigned phase_error(uint8_t got, uint8_t expected) {
    unsigned forward = (uint8_t)(got - expected);
    unsigned backward = (uint8_t)(expected - got);
    return forward < backward ? forward : backward;
}

static void test_clock(uint32_t clock) {
    PMChipBus bus;
    SidState sid;
    Event events[6];
    const uint16_t reg = 0x1000;
    const unsigned frames = 8192;
    uint64_t cycles, phase;
    size_t count = tone(events, 0, 2, reg);
    /* Saw is the direct accumulator byte exposed through OSC3. */
    events[4].value = 0x21;
    init(&bus, &sid, PM_SID_6581, clock);
    render_events(&bus, left, frames, events, count, 251);
    cycles = ((uint64_t)clock * frames) / ((uint64_t)RATE * 1000u);
    phase = (cycles * reg) & 0xffffffu;
    assert(phase_error(pm_sid_read(&sid, 27), (uint8_t)(phase >> 16)) <= 1);
    assert(pm_sid_read(&sid, 28) > 0);
}

static void test_gate_reset(void) {
    PMChipBus bus;
    SidState sid;
    Event events[6], off;
    size_t count = tone(events, 0, 2, 0x1800);
    uint8_t held;
    init(&bus, &sid, PM_SID_6581, 985248401u);
    render_events(&bus, left, 3000, events, count, 127);
    held = pm_sid_read(&sid, 28);
    assert(held > 0);
    off = (Event){bus.frame, 18, 0x10};
    render_events(&bus, left, 3000, &off, 1, 127);
    assert(pm_sid_read(&sid, 28) < held);
    pm_chip_bus_reset(&bus);
    assert(pm_sid_read(&sid, 27) == 0 && pm_sid_read(&sid, 28) == 0);
}

static void test_blocks_noise_sync_ring(void) {
    PMChipBus a, b;
    SidState sa, sb;
    Event events[16];
    size_t count = tone(events, 0, 0, 0x1a00);
    events[count++] = (Event){0, 4, 0x83};
    events[count++] = (Event){0, 11, 0x17};
    events[count++] = (Event){0, 7, 0x00};
    events[count++] = (Event){0, 8, 0x28};
    events[count++] = (Event){0, 12, 0x00};
    events[count++] = (Event){0, 13, 0xf2};
    init(&a, &sa, PM_SID_6581, 985248401u);
    init(&b, &sb, PM_SID_6581, 985248401u);
    render_events(&a, left, SAMPLES, events, count, SAMPLES);
    render_events(&b, split, SAMPLES, events, count, 1);
    assert(!memcmp(left, split, sizeof(left)));
    { unsigned i, changes = 0; for (i = 1; i < SAMPLES; ++i) if (left[i] != left[i - 1]) ++changes; assert(changes > SAMPLES / 32u); }
}

static void test_mute_and_filter_models(void) {
    PMChipBus a, b;
    SidState sa, sb;
    Event events[12];
    size_t count = tone(events, 0, 0, 0x2600);
    unsigned i;
    int different = 0;
    events[count++] = (Event){0, 21, 0x07};
    events[count++] = (Event){0, 22, 0x40};
    events[count++] = (Event){0, 23, 0x11};
    events[count++] = (Event){0, 24, 0x1f};
    init(&a, &sa, PM_SID_6581, 985248401u);
    init(&b, &sb, PM_SID_8580, 985248401u);
    render_events(&a, left, 4096, events, count, 127);
    render_events(&b, split, 4096, events, count, 127);
    for (i = 512; i < 4096; ++i) { assert(left[i] >= -32768 && left[i] <= 32767); if (left[i] != split[i]) different = 1; }
    assert(different);
    pm_chip_bus_set_mute(&a, 1);
    /* A routed filter may finish its existing tail, while the oscillator must
       keep advancing.  Four thousand frames also catches a stuck filter. */
    for (i = 0; i < 16; ++i)
        assert(pm_chip_bus_render(&a, left, right, 256, 0, 0));
    for (i = 64; i < 256; ++i) assert(!left[i] && !right[i]);
    pm_chip_bus_set_mute(&a, 0);
    assert(pm_chip_bus_render(&a, left, right, 256, 0, 0));
    for (i = 0; i < 256; ++i) if (left[i]) return;
    assert(!"unmuting must preserve oscillator time and audible voice");
}

static int benchmark(void) {
    PMChipBus bus;
    SidState sid;
    Event events[21];
    clock_t start, finish;
    unsigned i;
    size_t count = tone(events, 0, 0, 0x2600);
    count += tone(events + count, 0, 1, 0x1800);
    count += tone(events + count, 0, 2, 0x4500);
    events[4].value = 0x17;
    events[10].value = 0x21;
    events[16].value = 0x81;
    events[count++] = (Event){0, 22, 88};
    events[count++] = (Event){0, 23, 0xa7};
    events[count++] = (Event){0, 24, 0x7f};
    init(&bus, &sid, PM_SID_8580, 1022727273u);
    render_events(&bus, left, 128, events, count, 128);
    start = clock();
    for (i = 0; i < 10000; ++i)
        assert(pm_chip_bus_render(&bus, left, right, 128, 0, 0));
    finish = clock();
    printf("%lu\n", (unsigned long)((finish - start) * 1000u / CLOCKS_PER_SEC));
    return 0;
}

int main(int argc, char **argv) {
    if (argc == 2 && !strcmp(argv[1], "--bench")) return benchmark();
    test_clock(985248401u);
    test_clock(1022727273u);
    test_gate_reset();
    test_blocks_noise_sync_ring();
    test_mute_and_filter_models();
    return 0;
}
