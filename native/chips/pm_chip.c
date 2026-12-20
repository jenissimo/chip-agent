#include "pm_chip.h"

#include <limits.h>
#include <string.h>

static int pm_chip_ready(const PMChipBus *bus) {
    const PMChipBackend *backend;
    if (!bus || !(backend = bus->backend) || !bus->state) return 0;
    return backend->info.api_version == PM_CHIP_API_VERSION &&
           backend->info.state_size && backend->reset && backend->write &&
           backend->set_mute && backend->step && bus->denominator;
}

static void pm_chip_apply_mute(PMChipBus *bus) {
    bus->backend->set_mute(bus->state,
        (bus->backend->info.capabilities & PM_CHIP_CAP_VOICE_MASK) ? bus->mute_mask : 0);
}

int pm_chip_bus_init(PMChipBus *bus, const PMChipBackend *backend, void *state,
                     size_t state_bytes, uint64_t clock_millihz, uint32_t sample_rate) {
    uint64_t denominator;
    if (!bus || !backend || !state || !sample_rate ||
        backend->info.api_version != PM_CHIP_API_VERSION ||
        !backend->info.state_size || state_bytes < backend->info.state_size ||
        !backend->reset || !backend->write || !backend->set_mute || !backend->step ||
        !clock_millihz) return 0;
    denominator = (uint64_t)sample_rate * 1000u;
    if (clock_millihz / denominator > UINT32_MAX ||
        (clock_millihz / denominator == UINT32_MAX &&
         clock_millihz % denominator)) return 0;
    memset(bus, 0, sizeof(*bus));
    bus->backend = backend;
    bus->state = state;
    bus->denominator = denominator;
    bus->cycles_per_frame = (uint32_t)(clock_millihz / denominator);
    bus->cycle_residue = clock_millihz % denominator;
    pm_chip_bus_reset(bus);
    return 1;
}

void pm_chip_bus_reset(PMChipBus *bus) {
    if (!pm_chip_ready(bus)) return;
    bus->frame = 0;
    bus->remainder = 0;
    bus->backend->reset(bus->state);
    pm_chip_apply_mute(bus);
}

void pm_chip_bus_set_mute(PMChipBus *bus, uint64_t mask) {
    if (!pm_chip_ready(bus)) return;
    bus->mute_mask = mask;
    pm_chip_apply_mute(bus);
}

static int pm_chip_writes_valid(const PMChipBus *bus, uint32_t frames,
                                const PMChipWrite *writes, size_t count) {
    uint64_t end, previous = 0;
    size_t i;
    if (!count) return 1;
    if (!writes) return 0;
    end = bus->frame + frames;
    for (i = 0; i < count; ++i) {
        if (writes[i].frame < bus->frame || writes[i].frame >= end ||
            (i && writes[i].frame < previous)) return 0;
        previous = writes[i].frame;
    }
    return 1;
}

int pm_chip_bus_render(PMChipBus *bus, int32_t *left, int32_t *right, uint32_t frames,
                       const PMChipWrite *writes, size_t write_count) {
    size_t next = 0;
    uint32_t i;
    if (!pm_chip_ready(bus) || (frames && (!left || !right)) ||
        (frames && bus->frame > UINT64_MAX - frames) ||
        !pm_chip_writes_valid(bus, frames, writes, write_count)) return 0;
    for (i = 0; i < frames; ++i) {
        uint64_t sum;
        uint32_t cycles;
        int32_t l, r;
        while (next < write_count && writes[next].frame == bus->frame) {
            bus->backend->write(bus->state, writes[next].address, writes[next].value);
            ++next;
        }
        sum = bus->remainder + bus->cycle_residue;
        cycles = bus->cycles_per_frame;
        if (sum >= bus->denominator) {
            sum -= bus->denominator;
            ++cycles;
        }
        bus->remainder = sum;
        bus->backend->step(bus->state, cycles, &l, &r);
        left[i] = l;
        right[i] = r;
        ++bus->frame;
    }
    return 1;
}
