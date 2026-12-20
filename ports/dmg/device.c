/* Standalone cartridge benchmark. The cartridge needs no host writes or SRAM. */
#include <gb/gb.h>
#include <stdio.h>
#include "gbm.h"
#include "portable.h"

volatile uint16_t bins[256], ticks, mean_cost, p99_cost, max_cost;
volatile uint8_t fired, ready;
static uint8_t countdown;

static void measure(void) {
    uint8_t cost;
    if (ticks == 1200) return;
    if (!countdown) {
        if (gbm_sfx(0)) ++fired;
        countdown = 40;
    }
    --countdown;
    DIV_REG = 0;
    gbm_tick();
    cost = DIV_REG;
    ++bins[cost];
    ++ticks;
}

void main(void) {
    uint16_t i, count = 0;
    uint32_t sum = 0;
    printf("\n CHIPAGENT / DMG\n PORTABLE + COIN\n\n 1200 VBLANKS\n");
    gbm_init();
    gbm_duck(8, 2);
    gbm_play(song, 0);
    gbm_sfx_bank(song, 0);
    CRITICAL { add_VBL(measure); }
    set_interrupts(VBL_IFLAG);
    while (ticks < 1200) vsync();
    gbm_stop();
    for (i = 0; i < 256; ++i) {
        if (!bins[i]) continue;
        max_cost = i * 64 + 32;
        sum += (uint32_t)bins[i] * max_cost;
        count += bins[i];
        if (!p99_cost && count > 1188) p99_cost = max_cost;
    }
    mean_cost = (uint16_t)((sum + 600) / 1200);
    printf("\n M-CYCLES PER TICK\n MEAN %u\n P99  %u\n MAX  %u\n SFX  %u\n\n RESET TO REPEAT\n",
           mean_cost, p99_cost, max_cost, (uint16_t)fired);
    ready = 1;
    while (1) vsync();
}
