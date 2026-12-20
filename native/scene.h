/* No ownership, no allocation. All transport decisions happen at boundaries
   provided by the game. Both buses must have been started at the same rate. */
#ifndef PM_SCENE_H
#define PM_SCENE_H
#include "director/director.h"
#include "layers/layers.h"
#ifdef __cplusplus
extern "C" {
#endif
void pm_scene_render(PMDirector *music, PMEffects *effects, int16_t *stereo,
                     uint32_t frames);
#ifdef __cplusplus
}
#endif
#endif
