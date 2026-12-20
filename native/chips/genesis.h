#ifndef PM_GENESIS_H
#define PM_GENESIS_H
#include "pm_chip.h"
#ifdef __cplusplus
extern "C" {
#endif
extern const PMChipBackend pm_genesis_backend;
int pm_genesis_construct(void *state);
void pm_genesis_destroy(void *state);
#ifdef __cplusplus
}
#endif
#endif
