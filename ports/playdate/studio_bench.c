/* Real GBM4 music, 44.1 kHz stereo. File loading stays off the audio thread. */
#include "pd_api.h"
#include "chip.h"
#include <string.h>

static PlaydateAPI *pd;
static Chip chip;
static SoundSource *source;
static uint8_t *bank, *songs[3];
static const char *names[] = {"menu", "play", "multi"};
static unsigned phase;
static struct Result {
    unsigned frames, calls, us, peak, late, silent;
    int64_t sum;
} results[3];

static uint8_t *read_asset(const char *path, int samples) {
    FileStat st;
    if (pd->file->stat(path,&st) || !st.size) return NULL;
    SDFile *f = pd->file->open(path,kFileRead);
    if (!f) return NULL;
    uint8_t *p = pd->system->realloc(NULL,st.size);
    int ok = p && pd->file->read(f,p,st.size) == (int)st.size;
    pd->file->close(f);
    if (!ok || (samples ? gbm_sample_bank_check(p,st.size) :
        gbm_check(p,st.size) || !gbm_sample_bank_match(p,bank))) {
        pd->system->realloc(p,0);
        return NULL;
    }
    return p;
}

static int render(void *ctx, int16_t *l, int16_t *r, int n) {
    (void)ctx;
    unsigned i = __atomic_load_n(&phase,__ATOMIC_RELAXED);
    if (i >= 3 || n <= 0) return 0;
    struct Result *m = &results[i];
    float start = pd->system->getElapsedTime();
    if (!m->calls) {
        chip_init(&chip,44100);
        chip_post_bank(&chip,CHIP_PLAY,0,0,songs[i],bank);
    }
    int active = chip_render(&chip,l,r,n);
    float elapsed = pd->system->getElapsedTime() - start;
    unsigned us = (unsigned)(elapsed*1000000.f + .5f);
    m->us += us;
    if (us > m->peak) m->peak = us;
    m->late += elapsed*44100.f > n;
    m->silent += !active;
    ++m->calls;
    m->frames += n;
    if (active) for (int j=0;j<n;j++) m->sum += (int32_t)l[j]*l[j];
    if (m->frames >= 8*44100) __atomic_store_n(&phase,i+1,__ATOMIC_RELEASE);
    return active;
}

static int update(void *ctx) {
    (void)ctx;
    static unsigned shown;
    static char *lines[3];
    unsigned count = __atomic_load_n(&phase,__ATOMIC_ACQUIRE);
    while (shown < count) {
        struct Result *m = &results[shown];
        unsigned load = (unsigned)(m->us*44.1f/m->frames+.5f);
        pd->system->logToConsole("PMGB4 " CORE_NAME " %s frames=%d calls=%d us=%d peak=%d late=%d silent=%d power=%d",
            names[shown],m->frames,m->calls,m->us,m->peak,m->late,m->silent,(int)(m->sum/m->frames));
        pd->system->formatString(&lines[shown],"%s   %d.%d%%    %dus   late %d",
            names[shown],load/10,load%10,m->peak,m->late);
        ++shown;
    }
    pd->graphics->clear(kColorWhite);
    const char title[] = "Overturn / GBM4 / " CORE_NAME;
    pd->graphics->drawText(title,sizeof(title)-1,kASCIIEncoding,10,16);
    for (unsigned i=0;i<shown;i++)
        pd->graphics->drawText(lines[i],strlen(lines[i]),kASCIIEncoding,10,54+i*34);
    return 1;
}

int eventHandler(PlaydateAPI *api, PDSystemEvent event, uint32_t arg) {
    (void)arg;
    if (event == kEventInit) {
        pd = api;
        bank = read_asset("samples.bin",1);
        songs[0] = read_asset("menu.bin",0);
        songs[1] = read_asset("play.bin",0);
        songs[2] = read_asset("multi.bin",0);
        if (!bank || !songs[0] || !songs[1] || !songs[2]) {
            pd->system->error("Invalid studio bank or score");
            return 0;
        }
        pd->system->resetElapsedTime();
        source = pd->sound->addSource(render,NULL,1);
        pd->system->setUpdateCallback(update,NULL);
    } else if (event == kEventTerminate && source && pd->sound->removeSource(source)) {
        for (int i=0;i<3;i++) pd->system->realloc(songs[i],0);
        pd->system->realloc(bank,0);
    }
    return 0;
}
