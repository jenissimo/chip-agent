/* Benchmark trusted, generated GBM2 buffers without the PCM synthesizer. */
#include "../core/chip.h"

unsigned pm_ticks(const uint8_t *song, unsigned count) {
    static Chip chip;
    unsigned i, progress = 0;
    chip_init(&chip, 44100);
    gbm_play(&chip.gbm, song);
    for (i = 0; i < count; ++i) {
        gbm_tick(&chip.gbm);
        progress += chip.gbm.row + 256u * chip.gbm.order;
    }
    return progress;
}
