#ifndef PM_STATE_H
#define PM_STATE_H
#include "pm.h"
#ifdef __cplusplus
extern "C" {
#endif
/* Control-thread API. Both save and restore require an initialized PM.
   The original resource is identified by its bytes and is never copied. */
uint32_t pm_resource_id(const uint8_t *data, size_t size);
size_t pm_state_save(const PM *pm, uint8_t *out, size_t cap);
int pm_state_load(PM *pm, const uint8_t *in, size_t bytes);
#ifdef __cplusplus
}
#endif
#endif
