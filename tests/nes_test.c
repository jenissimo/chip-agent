#include "native/chips/nes/nes.h"
#include <assert.h>
#include <stdint.h>
#include <string.h>
enum { RATE = 48000, FRAMES = 256 };

static void w(NESState *n, uint16_t a, uint8_t v) {
  pm_nes_backend.write(n, a, v);
}
static void pulse(NESState *n) {
  w(n, 0x4000, 0xbf);
  w(n, 0x4002, 0xfd);
  w(n, 0x4015, 1);
  w(n, 0x4003, 0xf8);
}

static void blocks(void) {
  NESState one, split;
  PMChipBus a, b;
  PMChipWrite writes[] = {{0, 0x4000, 0xbf},
                          {0, 0x4002, 0xfd},
                          {0, 0x4015, 1},
                          {0, 0x4003, 0xf8},
                          {137, 0x4001, 0x8a}};
  int32_t l[FRAMES], r[FRAMES], sl[FRAMES], sr[FRAMES];
  unsigned at = 0;
  size_t next = 0;
  assert(pm_chip_bus_init(&a, &pm_nes_backend, &one, sizeof(one),
                          PM_NES_CLOCK_MILLIHZ, RATE));
  assert(pm_chip_bus_init(&b, &pm_nes_backend, &split, sizeof(split),
                          PM_NES_CLOCK_MILLIHZ, RATE));
  assert(pm_chip_bus_render(&a, l, r, FRAMES, writes, 5));
  while (at < FRAMES) {
    PMChipWrite local[5];
    unsigned count = 0, amount = at % 3 == 0 ? 1 : at % 3 == 1 ? 17 : 46;
    size_t first = next;
    if (amount > FRAMES - at)
      amount = FRAMES - at;
    while (next < 5 && writes[next].frame < at + amount)
      local[count++] = writes[next++];
    assert(
        pm_chip_bus_render(&b, sl + at, sr + at, amount, local, next - first));
    at += amount;
  }
  assert(!memcmp(l, sl, sizeof(l)) && !memcmp(r, sr, sizeof(r)));
  for (at = 0; at != FRAMES && !l[at]; ++at) {
  }
  assert(at != FRAMES);
}
static void channels(void) {
  NESState n;
  int32_t l, r;
  unsigned phase, shift;
  pm_nes_backend.reset(&n);
  pulse(&n);
  /* Pulse timer is clocked every other CPU cycle. With period 253, its
     eight duty positions advance exactly every 508 CPU clocks. */
  pm_nes_backend.step(&n, 1, &l, &r);
  phase = n.pulse[0].phase;
  pm_nes_backend.step(&n, 508, &l, &r);
  assert(n.pulse[0].phase == ((phase + 1) & 7));
  pm_nes_backend.step(&n, 491, &l, &r);
  phase = n.pulse[0].phase;
  pm_nes_backend.set_mute(&n, 1);
  pm_nes_backend.step(&n, 1000, &l, &r);
  assert(n.pulse[0].phase != phase);
  pm_nes_backend.set_mute(&n, 0);
  pm_nes_backend.reset(&n);
  w(&n, 0x4008, 0x85);
  w(&n, 0x400a, 0x40);
  w(&n, 0x4015, 4);
  w(&n, 0x400b, 0xf8);
  pm_nes_backend.step(&n, 8000, &l, &r);
  assert(n.triangle.phase);
  pm_nes_backend.reset(&n);
  w(&n, 0x400c, 0x3f);
  w(&n, 0x400e, 0x80);
  w(&n, 0x4015, 8);
  w(&n, 0x400f, 0xf8);
  shift = n.noise.shift;
  pm_nes_backend.step(&n, 5000, &l, &r);
  assert(n.noise.shift != shift);
}
static void dmc_status(void) {
  NESState n;
  static uint8_t rom[32768];
  int32_t l, r;
  unsigned i;
  memset(rom, 0xff, sizeof(rom));
  pm_nes_backend.reset(&n);
  pm_nes_memory(&n, rom, sizeof(rom));
  w(&n, 0x4010, 0x80);
  w(&n, 0x4011, 64);
  w(&n, 0x4012, 0);
  w(&n, 0x4013, 0);
  w(&n, 0x4015, 16);
  for (i = 0; i < 8000; ++i)
    pm_nes_backend.step(&n, 1, &l, &r);
  assert(n.dmc.output > 64);
  assert(n.dmc.irq);
  assert(pm_nes_status(&n) & 0x80);
  w(&n, 0x4010, 0);
  assert(!(pm_nes_status(&n) & 0x80));
  pm_nes_backend.reset(&n);
  w(&n, 0x4017, 0);
  pm_nes_backend.step(&n, 29830, &l, &r);
  assert(pm_nes_status(&n) & 0x40);
  assert(!(pm_nes_status(&n) & 0x40));
}
int main(void) {
  blocks();
  channels();
  dmc_status();
  return 0;
}
