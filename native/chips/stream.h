#ifndef PM_STREAM_H
#define PM_STREAM_H
#include "pm_chip.h"
#ifdef __cplusplus
extern "C" {
#endif

/* Link one selected device per library. Allocate a zero-filled, suitably
   aligned block of pm_stream_size() bytes before init. Close once after
   successful init on the control thread. Calls on one stream are serial. */
typedef struct PMStream PMStream;
size_t pm_stream_size(void);
int pm_stream_init(PMStream *stream, uint32_t rate, uint64_t clock_millihz,
                   unsigned model, uint64_t mute);
void pm_stream_close(PMStream *stream);
#ifdef PM_NES
/* Before playback, supply CPU bytes starting at $8000. Keep them alive until close. */
int pm_stream_memory(PMStream *stream, const uint8_t *data, size_t size);
#endif
/* Absolute PMChipWrite frames, 0..1024 output frames per callback. */
int pm_stream_render(PMStream *stream, int16_t *interleaved, uint32_t frames,
                     const PMChipWrite *writes, size_t count);
#ifdef __cplusplus
}
#endif
#endif
