/* Portable, caller-owned bridge for cycle-clocked sound-chip backends. */
#ifndef PROC_MUSIC_CHIP_H
#define PROC_MUSIC_CHIP_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#define PM_CHIP_API_VERSION 1u

/* A backend advertises facts, never a request to allocate or negotiate. */
enum {
    PM_CHIP_CAP_STEREO = 1u << 0,
    PM_CHIP_CAP_VOICE_MASK = 1u << 1,
    PM_CHIP_CAP_CYCLE_ACCURATE = 1u << 2,
    PM_CHIP_CAP_REGISTER_TRACE = 1u << 3
};

typedef struct PMChipInfo {
    uint32_t api_version;
    uint32_t state_size;
    uint32_t capabilities;
    const char *name; /* Static ASCII identifier. The caller never frees it. */
} PMChipInfo;

/* All callbacks run on the audio thread. `step` must advance by exactly cycles,
   including zero-cycle calls, and must always initialize both output values. */
typedef struct PMChipBackend {
    PMChipInfo info;
    void (*reset)(void *state);
    void (*write)(void *state, uint16_t address, uint8_t value);
    void (*set_mute)(void *state, uint64_t mask);
    void (*step)(void *state, uint32_t cycles, int32_t *left, int32_t *right);
} PMChipBackend;

/* A register change applies immediately before rendering its absolute frame.
   Input order is observable when multiple writes have the same frame. */
typedef struct PMChipWrite {
    uint64_t frame;
    uint16_t address;
    uint8_t value;
} PMChipWrite;

/* No resource is owned by the bus. backend and state stay valid until it ends. */
typedef struct PMChipBus {
    const PMChipBackend *backend;
    void *state;
    uint64_t denominator;
    uint64_t cycle_residue;
    uint64_t remainder;
    uint64_t frame;
    uint64_t mute_mask;
    uint32_t cycles_per_frame;
} PMChipBus;

/* clock_millihz is chip cycles per second times 1000. This preserves fractional
   clocks without floats. sample_rate is whole output frames per second. */
int pm_chip_bus_init(PMChipBus *bus, const PMChipBackend *backend, void *state,
                     size_t state_bytes, uint64_t clock_millihz, uint32_t sample_rate);
void pm_chip_bus_reset(PMChipBus *bus);
void pm_chip_bus_set_mute(PMChipBus *bus, uint64_t mask);

/* Validates the complete write list before changing state or output. Writes must
   lie in [bus->frame, bus->frame + frames), sorted by non-decreasing frame.
   `left` and `right` are one signed-32 PCM pair per requested output frame.
   The bus applies mute_mask only through VOICE_MASK backends and never
   substitutes their PCM. Clocks, writes and backend state still advance. */
int pm_chip_bus_render(PMChipBus *bus, int32_t *left, int32_t *right, uint32_t frames,
                       const PMChipWrite *writes, size_t write_count);

#ifdef __cplusplus
}
#endif
#endif
