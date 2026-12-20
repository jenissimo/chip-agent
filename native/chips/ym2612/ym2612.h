/* Optional YM2612 backend. Construct/destroy it on the control thread. */
#ifndef PROC_MUSIC_YM2612_H
#define PROC_MUSIC_YM2612_H

#include <stddef.h>
#include <stdint.h>

#include "../pm_chip.h"

#ifdef __cplusplus
extern "C" {
#endif

/* `impl` is private C++ storage. It is allocated only by construct(). */
typedef struct PMYM2612State {
    void *impl;
    uint64_t mute_mask;
} PMYM2612State;

extern const PMChipBackend pm_ym2612_backend;

/* The state must be zero-initialized, at least info.state_size bytes, and
   suitably aligned for PMYM2612State. Calling construct twice or using a null
   pointer fails. destroy is idempotent. */
int pm_ym2612_construct(void *state);
void pm_ym2612_destroy(void *state);
/* Copy a complete checkpoint between two constructed chips of the same
   model. Pause both chips first. Storage remains independently owned. */
int pm_ym2612_copy(PMYM2612State *dst, const PMYM2612State *src);

/* Fixed OPN2 state created by construct, excluding allocator headers. */
size_t pm_ym2612_heap_bytes(void);

/* Port 0/2 selects a register, 1/3 writes data. */
void pm_ym2612_write_port(void *state, unsigned port, uint8_t value);
/* Readback is status-port compatible. Address 0 returns status, 1/3 return
   zero for YM2612 data reads. It is safe before construction and returns 0. */
uint8_t pm_ym2612_read(const void *state, uint16_t address);

#ifdef __cplusplus
}
#endif
#endif
