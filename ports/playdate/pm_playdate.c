#include "pm_playdate.h"

#include <string.h>

_Static_assert((PM_PLAYDATE_QUEUE & (PM_PLAYDATE_QUEUE - 1u)) == 0,
               "PM_PLAYDATE_QUEUE must be a power of two");

static void pm_pd_fence(void) {
#if defined(__GNUC__) || defined(__clang__)
    __sync_synchronize();
#endif
}

static int pm_pd_post(PMPlaydate *audio, const PMPlaydateCmd *cmd) {
    uint8_t at, next;
    if (!audio || !cmd) return 0;
    at = audio->write;
    next = (uint8_t)((at + 1u) & (PM_PLAYDATE_QUEUE - 1u));
    if (next == audio->read) return 0;
    audio->command[at] = *cmd;
    pm_pd_fence();
    audio->write = next;
    return 1;
}

void pm_playdate_init(PMPlaydate *audio, uint32_t rate) {
    if (!audio) return;
    memset(audio, 0, sizeof(*audio));
    audio->rate = rate;
}

int pm_playdate_load(PMPlaydate *audio, const uint8_t *data, size_t bytes, uint32_t seed) {
    PMPlaydateCmd cmd;
    if (!data || bytes > UINT32_MAX) return 0;
    memset(&cmd, 0, sizeof(cmd));
    cmd.op = PM_PD_LOAD;
    cmd.value.load.data = data;
    cmd.value.load.bytes = (uint32_t)bytes;
    cmd.value.load.seed = seed;
    return pm_pd_post(audio, &cmd);
}

int pm_playdate_stop(PMPlaydate *audio) {
    PMPlaydateCmd cmd;
    memset(&cmd, 0, sizeof(cmd)); cmd.op = PM_PD_STOP;
    return pm_pd_post(audio, &cmd);
}

int pm_playdate_mask(PMPlaydate *audio, uint16_t mask) {
    PMPlaydateCmd cmd;
    memset(&cmd, 0, sizeof(cmd)); cmd.op = PM_PD_MASK; cmd.mask = mask;
    return pm_pd_post(audio, &cmd);
}

int pm_playdate_sfx(PMPlaydate *audio, const char *name) {
    PMPlaydateCmd cmd;
    size_t len;
    if (!name || !(len = strlen(name)) || len > 15) return 0;
    memset(&cmd, 0, sizeof(cmd)); cmd.op = PM_PD_SFX;
    memcpy(cmd.value.sfx, name, len);
    return pm_pd_post(audio, &cmd);
}

static void pm_pd_drain(PMPlaydate *audio) {
    /* A producer that posts continuously waits for the next chunk.  The
       callback still gets a bounded amount of command work this time. */
    uint8_t until = audio->write;
    while (audio->read != until) {
        PMPlaydateCmd cmd = audio->command[audio->read];
        pm_pd_fence();
        audio->read = (uint8_t)((audio->read + 1u) & (PM_PLAYDATE_QUEUE - 1u));
        if (cmd.op == PM_PD_LOAD) {
            audio->ready = (uint8_t)pm_init(&audio->player, cmd.value.load.data,
                cmd.value.load.bytes, audio->rate, cmd.value.load.seed);
        } else if (cmd.op == PM_PD_STOP) {
            audio->ready = 0;
        } else if (cmd.op == PM_PD_MASK && audio->ready) {
            pm_mask(&audio->player, cmd.mask);
        } else if (cmd.op == PM_PD_SFX && audio->ready) {
            (void)pm_sfx(&audio->player, cmd.value.sfx);
        }
    }
}

int pm_playdate_render(void *context, int16_t *left, int16_t *right, int length) {
    PMPlaydate *audio = context;
    int16_t interleaved[PM_PLAYDATE_CHUNK * 2];
    int offset = 0, any = 0;
    if (!audio || !left || length < 0) return 0;
    while (offset < length) {
        int n = length - offset, i;
        if (n > (int)PM_PLAYDATE_CHUNK) n = PM_PLAYDATE_CHUNK;
        pm_pd_drain(audio);
        if (audio->ready) pm_render(&audio->player, interleaved, (uint32_t)n);
        else memset(interleaved, 0, (size_t)n * sizeof(*interleaved) * 2u);
        for (i = 0; i < n; ++i) {
            left[offset + i] = interleaved[2 * i];
            if (right) right[offset + i] = interleaved[2 * i + 1];
            any |= interleaved[2 * i] | interleaved[2 * i + 1];
        }
        offset += n;
    }
    return any != 0;
}
