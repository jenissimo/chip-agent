/* Optional YM3812/YMF262 backend. Construction allocates only on a control
   thread. All register and render calls are allocation-free. */
#ifndef PROC_MUSIC_OPL_H
#define PROC_MUSIC_OPL_H

#include <stddef.h>
#include <stdint.h>
#include "../pm_chip.h"

#ifdef __cplusplus
extern "C" {
#endif

enum { PM_OPL2 = 3812, PM_OPL3 = 262 };
#define PM_OPL2_CLOCK_MILLIHZ UINT64_C(3579545000)
#define PM_OPL3_CLOCK_MILLIHZ UINT64_C(14318180000)

typedef struct PMOplState {
    void *impl;
    uint64_t mute_mask;
    uint16_t model;
    uint8_t four_op;
    uint8_t opl3_enabled;
} PMOplState;

extern const PMChipBackend pm_opl_backend;

/* `state` must be zero-initialized, aligned for PMOplState, and at least
   pm_opl_backend.info.state_size bytes. model is PM_OPL2 or PM_OPL3. */
int pm_opl_construct(void *state, unsigned model);
void pm_opl_destroy(void *state);
/* Copy a complete checkpoint between two constructed chips of the same
   model. Pause both chips first. Storage remains independently owned. */
int pm_opl_copy(PMOplState *dst, const PMOplState *src);
/* Port 0/2 selects a register, 1/3 writes data. OPL2 uses 0/1. */
void pm_opl_write_port(void *state, unsigned port, uint8_t value);
uint8_t pm_opl_read(const void *state, uint16_t address);
size_t pm_opl_heap_bytes(unsigned model);

#ifdef __cplusplus
}
#endif
#endif
