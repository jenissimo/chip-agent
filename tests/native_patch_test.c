#include "../native/pm.h"

#include <assert.h>
#include <string.h>

/* PM02: one music voice, one patched SFX, and a three-stage patch.
   The song turns its note off on row two.  The patch loops stages 0..1
   until release, then plays stage 2 exactly once. */
static const uint8_t score[] = {
    'P','M','0','2', 120,0, 4,1,1,1,1,1, 0,0,
    60,128,100,100, 255,0,0,100, 0,0,0,100, 0,0,0,100,
    'p','i','n','g',0,0,0,0,0,0,0,0,0,0,0,0, 2,1,1,
    64,128,80,100,
    1,3,0,2,
    2,1,12,100, 3,0,0,65, 4,2,244,30
};

static void frames(PM *pm, int n) {
    int16_t out[32];
    while (n) {
        int k = n > 16 ? 16 : n;
        pm_render(pm, out, (uint32_t)k);
        n -= k;
    }
}

static void test_patch_steps_and_release(void) {
    PM pm;
    assert(pm_init(&pm, score, sizeof(score), 1000, 1));
    assert(pm.patch_count == 1);
    assert(pm.music[0].patch == pm.patch_area);
    assert(pm.music[0].wave == 1);
    /* C4's patch starts at C5. */
    assert(pm.music[0].increment > 0);
    frames(&pm, 2);
    assert(pm.music[0].wave == 0);
    frames(&pm, 3);
    assert(pm.music[0].wave == 1);
    /* One music row is 125 samples at 120 BPM and 1 kHz. */
    frames(&pm, 120);
    assert(pm.music[0].patch_releasing);
    assert(pm.music[0].wave == 2);
    frames(&pm, 4);
    assert(pm.music[0].patch == NULL);
    assert(pm.music[0].target == 0);
}

static void test_patched_sfx_release_and_preemption(void) {
    PM pm;
    int16_t out[16];
    assert(pm_init(&pm, score, sizeof(score), 1000, 1));
    assert(pm_sfx(&pm, "ping"));
    pm_render(&pm, out, 1);
    assert(pm.sfx_slots[0].voice.patch_releasing);
    assert(pm.sfx_slots[0].voice.wave == 2);
    frames(&pm, 4);
    assert(pm.sfx_slots[0].voice.patch == NULL);
    /* Load two long effects from the same table, then steal a lower-priority one. */
    enum { FX = 30, RECORD = 23 };
    uint8_t pair[sizeof(score) + RECORD];
    memcpy(pair, score, FX + RECORD);
    memcpy(pair + FX + RECORD, score + FX, sizeof(score) - FX);
    pair[8] = 2;
    pair[FX + 17] = 50;
    pair[FX + RECORD] = 'd';
    pair[FX + RECORD + 16] = 3;
    assert(pm_init(&pm, pair, sizeof(pair), 1000, 1));
    assert(pm_sfx(&pm, "ping") && pm_sfx(&pm, "ping"));
    frames(&pm, 2);
    assert(!pm_sfx(&pm, "ping"));
    assert(pm_sfx(&pm, "ding"));
    const PMVoice *tail = &pm.sfx_slots[0].tail;
    assert(tail->gain && !tail->target && !tail->patch);
    assert(pm.sfx_slots[0].def == 1 && pm.sfx_slots[1].def == 0);
}

static void test_invalid_files(void) {
    uint8_t bad[sizeof(score)];
    PM pm;
    const size_t patch = 12 + 2 + 4 * 4 + 19 + 4;
    memcpy(bad, score, sizeof(bad));
    bad[11] = 0;
    assert(!pm_init(&pm, bad, sizeof(bad), 1000, 1));
    memcpy(bad, score, sizeof(bad));
    bad[patch + 4 + 1] = 4; /* First patch oscillator. */
    assert(!pm_init(&pm, bad, sizeof(bad), 1000, 1));
    memcpy(bad, score, sizeof(bad));
    bad[patch + 3] = 0; /* release starts at step zero */
    assert(!pm_init(&pm, bad, sizeof(bad), 1000, 1));
}

int main(void) {
    test_patch_steps_and_release();
    test_patched_sfx_release_and_preemption();
    test_invalid_files();
    return 0;
}
