#include "genesis.h"
#include "ym2612/ym2612.h"
#include "psg/psg.h"
#include <new>

namespace {
struct alignas(8) Rack {
    PSGState psg;
    unsigned residue;
    void *fm() { return this + 1; }
};

const PMChipBackend &fm = pm_ym2612_backend;
const PMChipBackend &psg = pm_psg_backend;

void reset(void *ptr) {
    auto &s = *static_cast<Rack *>(ptr);
    fm.reset(s.fm());
    psg.reset(&s.psg);
    s.residue = 0;
}

void mute(void *ptr, uint64_t mask) {
    auto &s = *static_cast<Rack *>(ptr);
    fm.set_mute(s.fm(), mask & 63);
    psg.set_mute(&s.psg, (mask >> 6) & 15);
}

void write_reg(void *ptr, uint16_t address, uint8_t value) {
    auto &s = *static_cast<Rack *>(ptr);
    if (address < 0x200) fm.write(s.fm(), address, value);
    else if (address == 0x200) psg.write(&s.psg, address, value);
}

void step(void *ptr, uint32_t cycles, int32_t *l, int32_t *r) {
    auto &s = *static_cast<Rack *>(ptr);
    int32_t a, b;
    uint64_t ticks = uint64_t(cycles) * 7 + s.residue;
    fm.step(s.fm(), cycles, l, r);
    psg.step(&s.psg, uint32_t(ticks / 15), &a, &b);
    s.residue = unsigned(ticks % 15);
    *l = (*l * 3 + a) / 4;
    *r = (*r * 3 + b) / 4;
}
}

int pm_genesis_construct(void *ptr) {
    auto *s = new(ptr) Rack{};
    return pm_ym2612_construct(s->fm());
}

void pm_genesis_destroy(void *ptr) {
    auto *s = static_cast<Rack *>(ptr);
    pm_ym2612_destroy(s->fm());
    s->~Rack();
}

const PMChipBackend pm_genesis_backend = {
    {PM_CHIP_API_VERSION, uint32_t(sizeof(Rack) + fm.info.state_size),
     PM_CHIP_CAP_STEREO | PM_CHIP_CAP_VOICE_MASK | PM_CHIP_CAP_REGISTER_TRACE, "genesis"},
    reset, write_reg, mute, step
};
