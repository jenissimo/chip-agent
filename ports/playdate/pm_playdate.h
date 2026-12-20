/* PM01 audio adapter for Playdate's C and Lua hosts.
   The game owns every score blob until pm_playdate_stop() has crossed the
   audio callback.  Commands are one producer (game/Lua) and one consumer
   (audio callback). */
#ifndef PROC_MUSIC_PLAYDATE_H
#define PROC_MUSIC_PLAYDATE_H

#include <stddef.h>
#include <stdint.h>

#include "pm.h"

#ifndef PM_PLAYDATE_QUEUE
#define PM_PLAYDATE_QUEUE 8u
#endif
#ifndef PM_PLAYDATE_CHUNK
#define PM_PLAYDATE_CHUNK 64u
#endif

enum { PM_PD_LOAD, PM_PD_STOP, PM_PD_MASK, PM_PD_SFX };

typedef struct PMPlaydateCmd {
    uint8_t op;
    uint8_t reserved;
    uint16_t mask;
    union {
        struct { const uint8_t *data; uint32_t bytes, seed; } load;
        char sfx[16];
    } value;
} PMPlaydateCmd;

typedef struct PMPlaydate {
    PM player;
    PMPlaydateCmd command[PM_PLAYDATE_QUEUE];
    volatile uint8_t write, read;
    volatile uint8_t ready;
    uint32_t rate;
} PMPlaydate;

void pm_playdate_init(PMPlaydate *audio, uint32_t rate);
int pm_playdate_load(PMPlaydate *audio, const uint8_t *data, size_t bytes, uint32_t seed);
int pm_playdate_stop(PMPlaydate *audio);
int pm_playdate_mask(PMPlaydate *audio, uint16_t mask);
int pm_playdate_sfx(PMPlaydate *audio, const char *name);
/* Playdate SoundSource callback. Returns nonzero when it wrote audio. */
int pm_playdate_render(void *context, int16_t *left, int16_t *right, int length);

#ifdef PM_PLAYDATE_LUA
typedef struct PlaydateAPI PlaydateAPI;
int pm_playdate_register(PlaydateAPI *api);
/* Removes the source before freeing Lua-owned score copies.  Game thread only. */
void pm_playdate_unregister(void);
#endif

#endif
