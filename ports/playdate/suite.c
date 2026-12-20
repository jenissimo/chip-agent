/* Real GBM4 music, 44.1 kHz stereo. File loading stays off the audio thread. */
#include "pd_api.h"
#include "gbm_playdate.h"
#include <string.h>
#include "pm_playdate.h"

static PlaydateAPI *pd;
static GbmPlaydate gb;
static SoundSource *source;
static PMPlaydate audio;
typedef struct {
    const char *name;
    const char *file;
    int effects;
    GbmQuality quality;
    uint8_t *data;
    unsigned size;
    const uint8_t *samples;
} Case;
static Case cases[] = {
    {"PM01", "lanterns",0}, {"PM01+1","lanterns",1}, {"PM01+2","lanterns",2},
    {"PM02","glass",0}, {"PM02+1","glass",1}, {"PM02x8","stress",2},
    {"DMG","dmg",0}, {"DMG+1","dmg2",1}, {"Vox","playdate",0}, {"Vox+1","playdate2",1},
    {"PCM","pcm",0}, {"Fuse","fuse",0},
    {"Menu","menu",0}, {"Play","play",0}, {"Multi","multi",0},
#ifdef PM_ECO_BENCH
    {"EcoVox","playdate",0,GBM_ECO}, {"EcoVox+1","playdate2",1,GBM_ECO},
    {"EcoPCM","pcm",0,GBM_ECO}, {"EcoFuse","fuse",0,GBM_ECO},
    {"EcoMenu","menu",0,GBM_ECO}, {"EcoPlay","play",0,GBM_ECO},
    {"EcoMulti","multi",0,GBM_ECO}
#endif
};
#define COUNT (sizeof(cases)/sizeof(*cases))
static uint8_t *bank, *hybrid;
static unsigned phase;
static char *lines[COUNT];
static struct Result {
    unsigned frames, calls, us, peak, late, silent, hash, next;
} results[COUNT];

static uint8_t *read_asset(const char *path, unsigned *bytes) {
    FileStat st;
    if (pd->file->stat(path,&st) || !st.size) return NULL;
    SDFile *f = pd->file->open(path,kFileRead);
    if (!f) return NULL;
    uint8_t *p = pd->system->realloc(NULL,st.size);
    int ok = p && pd->file->read(f,p,st.size) == (int)st.size;
    pd->file->close(f);
    if (!ok) { pd->system->realloc(p,0); return NULL; }
    *bytes = st.size;
    return p;
}

static int render(void *ctx, int16_t *l, int16_t *r, int n) {
    (void)ctx;
    unsigned i = __atomic_load_n(&phase,__ATOMIC_RELAXED);
    if (i >= COUNT || n <= 0) return 0;
    struct Result *m = &results[i];
    float start = pd->system->getElapsedTime();
    Case *c = &cases[i];
    int pm = c->data[0] == 'P';
    if (!m->calls) {
        if (pm) {
            pm_playdate_init(&audio,44100);
            pm_playdate_load(&audio,c->data,c->size,41);
        } else {
            gbm_playdate_init(&gb,c->quality);
            chip_post_bank(&gb.chip,CHIP_PLAY,0,0,c->data,c->samples);
            if (c->effects) chip_post(&gb.chip,CHIP_SFX_BANK,0,0,c->data);
        }
    }
    if (c->effects && m->frames >= m->next) {
        if (pm) {
            pm_playdate_sfx(&audio,c->data[3]=='2' ? "pearl" : "coin");
            if (c->effects==2) pm_playdate_sfx(&audio,c->data[3]=='2' ? "pearl" : "step");
        } else chip_post(&gb.chip,CHIP_SFX,0,0,NULL);
        m->next += 22050;
    }
    int active = pm ? pm_playdate_render(&audio,l,r,n) : gbm_playdate_render(&gb,l,r,n);
    float elapsed = pd->system->getElapsedTime() - start;
    unsigned us = (unsigned)(elapsed*1000000.f + .5f);
    m->us += us;
    if (us > m->peak) m->peak = us;
    m->late += elapsed*44100.f > n;
    m->silent += !active;
    ++m->calls;
    m->frames += n;
    if (active) for (int j=0;j<n;j++)
        m->hash = m->hash * 16777619u ^ ((uint16_t)l[j] | ((uint32_t)(uint16_t)r[j]<<16));
    if (m->frames >= 4*44100) __atomic_store_n(&phase,i+1,__ATOMIC_RELEASE);
    return active;
}

static int update(void *ctx) {
    (void)ctx;
    static unsigned shown;
    unsigned count = __atomic_load_n(&phase,__ATOMIC_ACQUIRE);
    while (shown < count) {
        struct Result *m = &results[shown];
        unsigned load = (unsigned)(m->us*44.1f/m->frames+.5f);
        pd->system->logToConsole("PMSUITE " CORE_NAME " %s frames=%d calls=%d us=%d peak=%d late=%d silent=%d hash=%x",
            cases[shown].name,m->frames,m->calls,m->us,m->peak,m->late,m->silent,m->hash);
        pd->system->formatString(&lines[shown],"%s   %d.%d%%    %dus   late %d",
            cases[shown].name,load/10,load%10,m->peak,m->late);
        ++shown;
    }
    pd->graphics->clear(kColorWhite);
    const char title[] = "ChipAgent 44.1 kHz / " CORE_NAME;
    pd->graphics->drawText(title,sizeof(title)-1,kASCIIEncoding,10,16);
    unsigned first = shown>5 ? shown-5 : 0;
    for (unsigned i=first;i<shown;i++)
        pd->graphics->drawText(lines[i],strlen(lines[i]),kASCIIEncoding,10,54+(i-first)*34);
    return 1;
}

int eventHandler(PlaydateAPI *api, PDSystemEvent event, uint32_t arg) {
    (void)arg;
    if (event == kEventInit) {
        pd = api;
        unsigned len;
        bank = read_asset("samples.bin",&len);
        if (!bank || gbm_sample_bank_check(bank,len)) { pd->system->error("Studio bank"); return 0; }
        hybrid = read_asset("hybrid.bin",&len);
        if (!hybrid || gbm_sample_bank_check(hybrid,len)) { pd->system->error("Hybrid bank"); return 0; }
        for (unsigned i=0; i<COUNT; ++i) {
            Case *c = &cases[i];
            char *path;
            pd->system->formatString(&path,"%s.bin",c->file);
            c->data = read_asset(path,&c->size);
            pd->system->realloc(path,0);
            if (!c->data || c->size<4) { pd->system->error("Missing %s",c->file); return 0; }
            if (c->data[0]=='P') {
                if (!pm_init(&audio.player,c->data,c->size,44100,41)) { pd->system->error("PM %s",c->file); return 0; }
            } else {
                if (c->data[2]==4) c->samples = !strcmp(c->file,"fuse") ? hybrid : bank;
                if (gbm_check(c->data,c->size) || !gbm_sample_bank_match(c->data,c->samples)) {
                    pd->system->error("GBM %s",c->file); return 0;
                }
            }
        }
        pd->system->resetElapsedTime();
        source = pd->sound->addSource(render,NULL,1);
        pd->system->setUpdateCallback(update,NULL);
    } else if (event == kEventTerminate && source && pd->sound->removeSource(source)) {
        for (unsigned i=0;i<COUNT;i++) {
            pd->system->realloc(cases[i].data,0);
            pd->system->realloc(lines[i],0);
        }
        pd->system->realloc(hybrid,0);
        pd->system->realloc(bank,0);
    }
    return 0;
}
