/* Optional Lua registration. Build this file only in a Playdate SDK target. */
#include "pm_playdate.h"

#ifdef PM_PLAYDATE_LUA
#include "pd_api.h"

#define PM_PD_BLOBS 8
static PlaydateAPI *pm_pd;
static PMPlaydate pm_audio;
static SoundSource *pm_source;
static uint8_t *pm_blob[PM_PD_BLOBS];
static uint32_t pm_blob_size[PM_PD_BLOBS];
static int pm_blob_count;

static int pm_pd_ensure(void) {
    if (pm_source) return 1;
    pm_playdate_init(&pm_audio, 44100);
    pm_source = pm_pd->sound->addSource(pm_playdate_render, &pm_audio, 1);
    return pm_source != NULL;
}

static int pm_pd_load(lua_State *state) {
    const char *bytes;
    size_t length = 0;
    uint8_t *copy;
    PM check;
    (void)state;
    bytes = pm_pd->lua->getArgBytes(1, &length);
    if (!bytes || length > UINT32_MAX || pm_blob_count == PM_PD_BLOBS ||
        !pm_init(&check, (const uint8_t *)bytes, length, 44100, 1)) goto fail;
    copy = pm_pd->system->realloc(NULL, length);
    if (!copy) goto fail;
    memcpy(copy, bytes, length);
    pm_blob[pm_blob_count] = copy;
    pm_blob_size[pm_blob_count++] = (uint32_t)length;
    pm_pd->lua->pushInt(pm_blob_count);
    return 1;
fail:
    pm_pd->lua->pushNil(); pm_pd->lua->pushString("invalid PM01 or no storage"); return 2;
}

/* Blob lengths are required for load; kept separately to avoid pointer arithmetic. */
static int pm_pd_play_fixed(lua_State *state) {
    int id = pm_pd->lua->getArgInt(1);
    int seed = pm_pd->lua->getArgCount() > 1 ? pm_pd->lua->getArgInt(2) : 1;
    (void)state;
    pm_pd->lua->pushBool(pm_pd_ensure() && id >= 1 && id <= pm_blob_count &&
        pm_playdate_load(&pm_audio, pm_blob[id - 1], pm_blob_size[id - 1], (uint32_t)seed));
    return 1;
}
static int pm_pd_stop(lua_State *state) { (void)state; pm_pd->lua->pushBool(pm_playdate_stop(&pm_audio)); return 1; }
static int pm_pd_mask(lua_State *state) { (void)state; pm_pd->lua->pushBool(pm_playdate_mask(&pm_audio, (uint16_t)pm_pd->lua->getArgInt(1))); return 1; }
static int pm_pd_sfx(lua_State *state) { (void)state; pm_pd->lua->pushBool(pm_playdate_sfx(&pm_audio, pm_pd->lua->getArgString(1))); return 1; }
static const lua_reg PM_PD_REG[] = {
    {"load", pm_pd_load}, {"play", pm_pd_play_fixed}, {"stop", pm_pd_stop},
    {"mask", pm_pd_mask}, {"sfx", pm_pd_sfx}, {NULL, NULL}
};
int pm_playdate_register(PlaydateAPI *api) {
    const char *error = NULL;
    pm_pd = api;
    return api && api->lua->registerClass("pmusic_native", PM_PD_REG, NULL, 1, &error);
}

void pm_playdate_unregister(void) {
    int i;
    /* removeSource detaches the callback before any retained score is freed. */
    if (pm_source && !pm_pd->sound->removeSource(pm_source)) return;
    pm_source = NULL;
    for (i = 0; i < pm_blob_count; ++i) pm_pd->system->realloc(pm_blob[i], 0);
    pm_blob_count = 0;
    memset(&pm_audio, 0, sizeof(pm_audio));
}
#endif
