/* Included only by the standalone benchmark. The game thread never posts
   commands here. The audio thread owns the player and publishes each row once. */
#include <string.h>
typedef struct {
    unsigned frames, calls, triggers, refused, total_us, max_us, late, timed;
} Measurement;

static Measurement results[3];
static unsigned finished;
static char *labels[3];

static int profile_render(void *ctx, int16_t *l, int16_t *r, int n) {
    static unsigned next;
    unsigned phase = __atomic_load_n(&finished, __ATOMIC_RELAXED);
    if (phase == 3 || n <= 0) return 0;
    Measurement *m = &results[phase];
    float start = pd->system->getElapsedTime();
    if (phase && !m->calls) pm_restart(&audio.player, 41);
    if (phase && m->frames >= next) {
        /* Trigger on the first callback at or after each half-second. */
        ++m->triggers;
        m->refused += !pm_sfx(&audio.player, "coin");
        if (phase == 2) m->refused += !pm_sfx(&audio.player, "step");
        next += 22050;
    }
    int audible = pm_playdate_render(ctx, l, r, n);
    float elapsed = pd->system->getElapsedTime() - start;
    unsigned us = elapsed > 0 ? (unsigned)(elapsed * 1000000.f + .5f) : 0;
    m->timed += us != 0;
    m->total_us += us;
    if (us > m->max_us) m->max_us = us;
    m->late += elapsed * 44100.f > n;
    ++m->calls;
    m->frames += (unsigned)n;
    if (m->frames >= 4 * 44100) {
        next = 0;
        __atomic_store_n(&finished, phase + 1, __ATOMIC_RELEASE);
    }
    return audible;
}

static int update(void *context) {
    static unsigned shown;
    unsigned count = __atomic_load_n(&finished, __ATOMIC_ACQUIRE);
    (void)context;
    while (shown < count) {
        Measurement *m = &results[shown];
        unsigned load = (unsigned)(m->total_us * 44.1f / m->frames + .5f);
        pd->system->logToConsole("PMBENCH1 fx=%d frames=%d calls=%d fired=%d refused=%d us=%d peak=%d late=%d timed=%d",
            shown, m->frames, m->calls, m->triggers, m->refused, m->total_us, m->max_us, m->late, m->timed);
        if (m->timed == m->calls && !m->refused)
            pd->system->formatString(&labels[shown], "%d    %d.%d%%    %dus    %d", shown, load/10, load%10, m->max_us, m->late);
        else
            pd->system->formatString(&labels[shown], "%d    timing unavailable", shown);
        ++shown;
    }
    pd->graphics->clear(kColorWhite);
    static const char title[] = "SFX   Load    Peak    Late blocks";
    pd->graphics->drawText(title, sizeof(title)-1, kASCIIEncoding, 10, 15);
    for (unsigned i = 0; i < shown; ++i)
        if (labels[i]) pd->graphics->drawText(labels[i], strlen(labels[i]), kASCIIEncoding, 10, 50 + 34*i);
    return 1;
}
