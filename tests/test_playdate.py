"""Host-mock tests for the allocation-free Playdate audio adapter."""
from __future__ import annotations

from pathlib import Path
import os
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


PROGRAM = r'''
#include <assert.h>
#include <string.h>
#include "ports/playdate/pm_playdate.h"

static const uint8_t song[] = {
    'P','M','0','1', 120,0, 4,1,1,1,1,0, 0,0,
    69,1,100,100, 0,0,0,100, 255,0,0,100, 0,0,0,100,
    'b','l','i','p',0,0,0,0,0,0,0,0,0,0,0,0, 4,20,2,
    84,1,100,100, 255,0,0,100
};

int main(void) {
    PMPlaydate adapter;
    PM direct;
    int16_t left[193], right[193], expected[193 * 2];
    int i, heard = 0;
    pm_playdate_init(&adapter, 44100);
    assert(pm_playdate_load(&adapter, song, sizeof(song), 7));
    assert(pm_init(&direct, song, sizeof(song), 44100, 7));
    pm_render(&direct, expected, 193);
    assert(pm_playdate_render(&adapter, left, right, 193));
    for (i = 0; i < 193; ++i) {
        assert(left[i] == right[i]);
        assert(left[i] == expected[2 * i]);
        if (left[i]) heard = 1;
    }
    assert(heard);
    assert(pm_playdate_mask(&adapter, 0));
    pm_playdate_render(&adapter, left, right, 193);
    for (i = 0; i < 193; ++i) assert(!left[i] && !right[i]);
    assert(pm_playdate_mask(&adapter, PM_MASK_MUSIC));
    pm_playdate_render(&adapter, left, right, 193);
    assert(memcmp(expected, left, sizeof(left)) != 0); /* Phase kept moving while muted. */

    pm_playdate_init(&adapter, 44100);
    assert(pm_playdate_load(&adapter, song, sizeof(song), 7));
    assert(pm_playdate_mask(&adapter, PM_MASK_SFX));
    assert(pm_playdate_sfx(&adapter, "blip"));
    assert(pm_init(&direct, song, sizeof(song), 44100, 7));
    pm_mask(&direct, PM_MASK_SFX);
    assert(pm_sfx(&direct, "blip"));
    pm_render(&direct, expected, 193);
    pm_playdate_render(&adapter, left, right, 193);
    for (i = 0; i < 193; ++i) assert(left[i] == expected[2 * i]);
    assert(pm_playdate_stop(&adapter));
    pm_playdate_render(&adapter, left, right, 193);
    for (i = 0; i < 193; ++i) assert(!left[i] && !right[i]);
    pm_playdate_init(&adapter, 44100);
    for (i = 0; i < (int)PM_PLAYDATE_QUEUE - 1; ++i) assert(pm_playdate_stop(&adapter));
    assert(!pm_playdate_stop(&adapter));
    return 0;
}
'''


PROFILE = r'''
#include <assert.h>
#include <stdio.h>
#include "ports/playdate/pm_playdate.h"
static PMPlaydate audio;
static float duration;
static float timer(void) {
    static int end;
    end = !end;
    return end ? 0.f : duration;
}
static void log_line(const char *fmt, ...) { (void)fmt; }
static char row[120];
static int label(char **out, const char *fmt, ...) {
    va_list ap; va_start(ap, fmt);
    int n = vsnprintf(row, sizeof row, fmt, ap);
    va_end(ap);
    *out = row;
    return n;
}
static void clear(int c) { (void)c; }
static void draw(const char *s, size_t n, int e, int x, int y) {
    (void)s; (void)n; (void)e; (void)x; (void)y;
}
enum {kColorWhite, kASCIIEncoding};
static struct {float (*getElapsedTime)(void); void (*logToConsole)(const char*,...);
    int (*formatString)(char**,const char*,...);} sys = {timer, log_line, label};
static struct {void (*clear)(int); void (*drawText)(const char*,size_t,int,int,int);} gfx = {clear,draw};
static struct {__typeof__(sys) *system; __typeof__(gfx) *graphics;} api = {&sys,&gfx}, *pd = &api;
#include "ports/playdate/profile.h"
int main(void) {
    int16_t l[441], r[441];
    pm_playdate_init(&audio, 44100);
    duration = .001f;
    for (int i=0; i<399; ++i) profile_render(&audio, l, r, 441);
    assert(!finished);
    duration = .011f;
    profile_render(&audio, l, r, 441);
    assert(finished == 1 && results[0].late == 1 && results[0].timed == 400);
    assert(results[0].total_us == 410000 && results[0].max_us == 11000);
    update(NULL);
    assert(strstr(row, "10.3%") && strstr(row, "11000us"));
    duration = 0;
    for (int i=0; i<400; ++i) profile_render(&audio, l, r, 441);
    assert(finished == 2 && !results[1].timed && results[1].refused == 8);
    update(NULL);
    assert(strstr(row, "timing unavailable"));
    return 0;
}
'''


class PlaydateAdapterTests(unittest.TestCase):
    def test_gbm_blocks_and_sample_cursor(self):
        self.run_program(r'''
#include <assert.h>
#include <string.h>
#include "ports/playdate/gbm_playdate.c"
#include "pmusic/gbm_core/core/vox.c"

static int cursor, rate, stop;
void chip_init(Chip *c, uint32_t hz) { (void)c; cursor = 0; rate = hz; }
int chip_render(Chip *c, int16_t *l, int16_t *r, int n) {
    (void)c;
    if (stop) return 0;
    while (n--) {
        *l++ = (cursor & 2) ? 32767 : -32768;
        *r++ = cursor++ * 23;
    }
    return 1;
}
int main(void) {
    GbmPlaydate p;
    int16_t l[512], r[512], x[512], y[512];
    gbm_playdate_init(&p, GBM_FULL);
    assert(rate == 44100 && gbm_playdate_render(&p,l,r,512) && cursor == 512);
    gbm_playdate_init(&p, GBM_ECO);
    assert(rate == 22050 && gbm_playdate_render(&p,l,r,512) && cursor == 256);
    assert(l[4] == -32768 && l[5] == -32768 && l[9] == 32767 && r[8] == 46);
    gbm_playdate_init(&p, GBM_ECO);
    for (int i = 0; i < 255; ++i) assert(gbm_playdate_render(&p,x+i,y+i,1));
    assert(gbm_playdate_render(&p,x+255,y+255,257));
    assert(!memcmp(x,l,sizeof l) && !memcmp(y,r,sizeof r) && cursor == 256);
    stop = 1;
    assert(gbm_playdate_render(&p,x,y,8) && y[0] == 254*23 && !y[7]);
    assert(!gbm_playdate_render(&p,x,y,8));

    assert(!gbm_playdate_render(&p,x,y,0));
    assert(!gbm_playdate_render(&p,x,y,256));
    stop = 0;
    assert(gbm_playdate_render(&p,x,y,256));
    assert(y[4] == 256*23 && cursor == 512);
    assert(gbm_playdate_render(&p,x,y,256) && cursor == 512);
    assert(y[4] == 384*23);

    static uint8_t bytes[65536];
    for (unsigned i = 0; i < sizeof bytes; ++i) bytes[i] = i * 173;
    VoxVoice v = {0};
    v.smp = bytes; v.smp_len = sizeof bytes;
    const float steps[] = {0.125f,0.333333f,0.50000762939453125f,1.99f,3.14159f};
    for (int base=128; base<=32768; base*=2)
    for (int j=-3; j<=3; ++j)
    for (unsigned t=0; t<sizeof steps/sizeof *steps; ++t) {
        Moving h = {0};
        h.on = 1;
        float pos = h.smp_pos = base + j*0.0625152587890625f;
        v.inc = steps[t];
        float out[64] = {0};
        sample8_block(&v,&h,317.25f,out,NULL,64);
        for (int i=0; i<64; ++i) {
            int k = (int)pos;
            float a = (int8_t)bytes[k], b = (int8_t)bytes[k+1];
            assert(out[i] == (a+(b-a)*(pos-k))*(317.25f/128));
            pos += v.inc;
        }
        assert(h.smp_pos == pos);
    }
    return 0;
}
''')

    def test_mocked_callback_queue_and_pcm(self) -> None:
        self.run_program(PROGRAM)

    def test_device_timer_and_budget(self) -> None:
        self.run_program("#include <stdarg.h>\n" + PROFILE)

    def run_program(self, program):
        compiler = shutil.which("clang") or shutil.which("cc")
        if not compiler and os.name == "nt":
            candidate = Path("C:/Program Files/LLVM/bin/clang.exe")
            compiler = str(candidate) if candidate.is_file() else None
        self.assertIsNotNone(compiler, "a C99 compiler is required")
        with tempfile.TemporaryDirectory(prefix="pm-playdate-") as temporary:
            directory = Path(temporary)
            source = directory / "mock.c"
            executable = directory / ("mock.exe" if os.name == "nt" else "mock")
            source.write_text(program)
            command = [compiler, "-std=c99", "-O2", "-Wall", "-Wextra", source,
                       ROOT / "ports/playdate/pm_playdate.c", ROOT / "native/pm.c",
                       "-ffp-contract=off", "-I", ROOT / "pmusic/gbm_core/core", "-I", ROOT, "-I", ROOT / "native", "-o", executable]
            subprocess.run(command, check=True, cwd=ROOT)
            subprocess.run([executable], check=True)


if __name__ == "__main__":
    unittest.main()
