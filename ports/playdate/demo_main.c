/* A minimal Playdate application.  Copy build/lanterns.pmb to music/ in the
   PDX.  It owns the file bytes until the source has been detached. */
#include "pd_api.h"
#include "pm_playdate.h"

#ifdef PM_GLASS
#define DEMO_TITLE "Glass Harbour"
#define DEMO_FX "pearl"
#define DEMO_SCORE "music/glass.pmb"
#else
#define DEMO_TITLE "ChipAgent M5"
#define DEMO_FX "coin"
#define DEMO_SCORE "music/lanterns.pmb"
#endif

static PlaydateAPI *pd;
static PMPlaydate audio;
static SoundSource *source;
static uint8_t *score;
static uint32_t score_bytes;
#ifdef PM_PROFILE
#include "profile.h"
#define DEMO_RENDER profile_render
#else
#define DEMO_RENDER pm_playdate_render
static PDButtons previous;

static int update(void *context) {
    PDButtons current, pushed, released;
    (void)context;
    pd->system->getButtonState(&current, &pushed, &released);
    if ((pushed & kButtonA) && !(previous & kButtonA)) (void)pm_playdate_sfx(&audio, DEMO_FX);
    previous = current;
    pd->graphics->clear(kColorWhite);
    pd->graphics->drawText(DEMO_TITLE, sizeof(DEMO_TITLE)-1, kASCIIEncoding, 16, 16);
    pd->graphics->drawText("A: " DEMO_FX, 2 + sizeof(DEMO_FX), kASCIIEncoding, 16, 40);
    return 1;
}
#endif

static int load_score(const char *path) {
    SDFile *file;
    FileStat stat;
    int size = pd->file->stat(path, &stat) ? 0 : (int)stat.size;
    if (size <= 0 || !(file = pd->file->open(path, kFileRead))) return 0;
    score = pd->system->realloc(NULL, (size_t)size);
    if (!score || pd->file->read(file, score, (unsigned int)size) != size) {
        pd->file->close(file); pd->system->realloc(score, 0); score = NULL; return 0;
    }
    pd->file->close(file); score_bytes = (uint32_t)size; return 1;
}

int eventHandler(PlaydateAPI *api, PDSystemEvent event, uint32_t arg) {
    (void)arg;
    if (event == kEventInit) {
        pd = api;
#ifdef PM_PROFILE
        pd->system->resetElapsedTime();
#endif
        pm_playdate_init(&audio, 44100);
        if (!load_score(DEMO_SCORE) ||
            !pm_playdate_load(&audio, score, score_bytes, 41) ||
            !(source = pd->sound->addSource(DEMO_RENDER, &audio, 1)))
            pd->system->error("ChipAgent demo could not start");
        pd->system->setUpdateCallback(update, NULL);
    }
    if (event == kEventTerminate) {
        if (!source || pd->sound->removeSource(source)) {
            source = NULL;
#ifdef PM_PROFILE
            for (unsigned i = 0; i < 3; ++i) pd->system->realloc(labels[i], 0);
#endif
            pd->system->realloc(score, 0); score = NULL;
        }
    }
    return 0;
}
