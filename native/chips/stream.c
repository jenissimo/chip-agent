/* Host ABI, compiled once per device. Optional C++ modules own their
   operator objects only between stream_init and stream_close. */
#include "stream.h"
#ifdef PM_GENESIS
#include "genesis.h"
#define PM_DEVICE pm_genesis_backend
#elif defined(PM_NES)
#include "nes/nes.h"
#define PM_DEVICE pm_nes_backend
#elif defined(PM_OPL)
#include "opl/opl.h"
#define PM_DEVICE pm_opl_backend
#else
#include "sid/sid.h"
#define PM_DEVICE pm_sid_backend
#define PM_SID
#endif

struct PMStream {
    PMChipBus bus;
    int32_t dc[2], alpha;
};

#ifdef __cplusplus
extern "C" {
#endif

size_t pm_stream_size(void) { return sizeof(PMStream) + PM_DEVICE.info.state_size; }

void pm_stream_close(PMStream *s) {
#ifdef PM_GENESIS
    if (s) pm_genesis_destroy(s + 1);
#elif defined(PM_OPL)
    if (s) pm_opl_destroy(s + 1);
#else
    (void)s;
#endif
}

int pm_stream_init(PMStream *s, uint32_t rate, uint64_t clock, unsigned model, uint64_t mute) {
    void *state;
    if (!s) return 0;
    state = s + 1;
    if (rate < 8000 || rate > 192000) return 0;
#ifdef PM_GENESIS
    if (model != 2612 || !pm_genesis_construct(state)) return 0;
#elif defined(PM_NES)
    if (model != 203) return 0;
#elif defined(PM_OPL)
    if (!pm_opl_construct(state, model)) return 0;
#else
    if ((model != 6581 && model != 8580) || clock > UINT32_MAX) return 0;
#endif
    if (!pm_chip_bus_init(&s->bus, &PM_DEVICE, state, PM_DEVICE.info.state_size, clock, rate)) {
        pm_stream_close(s);
        return 0;
    }
#ifdef PM_SID
    pm_sid_configure((SidState *)state, model, (uint32_t)clock);
#endif
    s->dc[0] = s->dc[1] = 0;
    s->alpha = 8235497 / rate; /* 20 Hz, 2*pi*f in Q16 */
    pm_chip_bus_set_mute(&s->bus, mute);
    return 1;
}

#ifdef PM_NES
int pm_stream_memory(PMStream *s, const uint8_t *data, size_t size) {
    if (!s || !data || size > 32768) return 0;
    pm_nes_memory((NESState *)(s + 1), data, size);
    return 1;
}
#else
static int32_t coupled(PMStream *s, unsigned side, int32_t x) {
    int32_t sample = x - s->dc[side] / 16384;
    s->dc[side] += sample * s->alpha / 4;
    return sample;
}

#endif

static int16_t clamp(int32_t x) {
    return x > 32767 ? 32767 : x < -32768 ? -32768 : (int16_t)x;
}

int pm_stream_render(PMStream *s, int16_t *out, uint32_t n,
                     const PMChipWrite *writes, size_t count) {
    int32_t l[1024], r[1024];
    uint32_t i;
    if (!s || (!out && n) || n > 1024 || !pm_chip_bus_render(&s->bus, l, r, n, writes, count)) return 0;
    for (i = 0; i < n; ++i) {
#ifdef PM_NES
        *out++ = clamp(l[i]);
        *out++ = clamp(r[i]);
#elif !defined(PM_SID)
        *out++ = clamp(coupled(s, 0, l[i]));
        *out++ = clamp(coupled(s, 1, r[i]));
#else
        int32_t sample = coupled(s, 0, l[i]);
        out[0] = out[1] = clamp(sample * 3 / 4);
        out += 2;
#endif
    }
    return 1;
}
#ifdef __cplusplus
}
#endif
