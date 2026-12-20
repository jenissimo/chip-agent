#include "scene.h"

void pm_scene_render(PMDirector *music, PMEffects *effects, int16_t *out, uint32_t frames) {
    int16_t fx[256];
    if (!music || !effects || !out) return;
    while (frames) {
        uint32_t i, n = frames > 128 ? 128 : frames;
        pm_dir_render(music, out, n);
        pm_fx_render(effects, fx, n);
        for (i = 0; i < n * 2; ++i) {
            int32_t sample = out[i] + fx[i];
            out[i] = (int16_t)(sample < -32768 ? -32768 : sample > 32767 ? 32767 : sample);
        }
        out += n * 2;
        frames -= n;
    }
}
