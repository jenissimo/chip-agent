"""C99 contract tests for the generic cycle-clocked chip bus."""
from pathlib import Path
import subprocess
import unittest

from pmusic.host import BUILD, ROOT
from pmusic.toolchain import compile_c


PROGRAM = r'''
#include <assert.h>
#include <stdint.h>
#include <string.h>
#include "native/chips/pm_chip.h"

typedef struct {
  uint64_t cycles, steps, mute, writes;
  uint8_t value, log[16], log_count;
} Counter;
static void reset(void *p) { memset(p, 0, sizeof(Counter)); }
static void write_reg(void *p, uint16_t address, uint8_t value) {
  Counter *s = p; assert(address == 0); s->value = value; s->log[s->log_count++] = value; ++s->writes;
}
static void mute(void *p, uint64_t value) { ((Counter *)p)->mute = value; }
static void step(void *p, uint32_t cycles, int32_t *l, int32_t *r) {
  Counter *s = p; s->cycles += cycles; ++s->steps;
  if (s->mute) *l = *r = 0;
  else { *l = (int32_t)(s->value * 100 + cycles); *r = -*l; }
}
static const PMChipBackend COUNT = {
  {PM_CHIP_API_VERSION, sizeof(Counter), PM_CHIP_CAP_STEREO | PM_CHIP_CAP_REGISTER_TRACE | PM_CHIP_CAP_VOICE_MASK, "counter"},
  reset, write_reg, mute, step
};
static const PMChipBackend COUNT_NO_MASK = {
  {PM_CHIP_API_VERSION, sizeof(Counter), PM_CHIP_CAP_STEREO, "counter-no-mask"},
  reset, write_reg, mute, step
};
static void init(PMChipBus *b, Counter *s, uint64_t clock, uint32_t rate) {
  assert(pm_chip_bus_init(b, &COUNT, s, sizeof(*s), clock, rate));
}
int main(void) {
  PMChipBus a, b; Counter sa, sb; int32_t l[4], r[4], split[4], sentinel[2] = {11, 12};
  PMChipWrite w[] = {{0,0,7},{2,0,9}}, bad[] = {{3,0,1},{2,0,2}}, outside[] = {{4,0,3},{6,0,4}};
  assert(sizeof(PMChipBus) <= 72);
  assert(!pm_chip_bus_init(&a, &COUNT, &sa, sizeof(sa) - 1, 1, 1));
  assert(!pm_chip_bus_init(&a, &COUNT, &sa, sizeof(sa), 0, 1));
  assert(!pm_chip_bus_init(&a, &COUNT, &sa, sizeof(sa),
         (uint64_t)UINT32_MAX * 1000 + 1, 1));
  init(&a, &sa, 3000000, 2000); /* 1.5 cycles/frame: 1,2,1,2 */
  assert(pm_chip_bus_render(&a, l, r, 4, w, 2));
  assert(l[0] == 701 && l[1] == 702 && l[2] == 901 && l[3] == 902);
  assert(r[2] == -901 && sa.cycles == 6 && sa.log_count == 2 && sa.log[1] == 9);
  init(&b, &sb, 3000000, 2000);
  assert(pm_chip_bus_render(&b, split, r, 2, w, 1));
  assert(pm_chip_bus_render(&b, split + 2, r + 2, 2, w + 1, 1));
  assert(!memcmp(l, split, sizeof l) && sb.cycles == sa.cycles);
  assert(!pm_chip_bus_render(&a, sentinel, sentinel, 2, bad, 2));
  assert(sentinel[0] == 11 && a.frame == 4 && sa.value == 9);
  assert(!pm_chip_bus_render(&a, sentinel, sentinel, 2, outside, 2));
  assert(sentinel[1] == 12 && a.frame == 4 && sa.value == 9);
  pm_chip_bus_set_mute(&a, 3); assert(sa.mute == 3);
  assert(pm_chip_bus_render(&a, l, r, 1, 0, 0) && !l[0] && !r[0] && sa.cycles == 7);
  pm_chip_bus_set_mute(&a, 0); assert(pm_chip_bus_render(&a, l, r, 1, 0, 0) && l[0] == 902);
  assert(pm_chip_bus_init(&b, &COUNT_NO_MASK, &sb, sizeof(sb), 3000000, 2000));
  pm_chip_bus_set_mute(&b, 3); assert(!sb.mute);
  assert(pm_chip_bus_render(&b, l, r, 1, 0, 0) && l[0]);
  pm_chip_bus_reset(&a); assert(a.frame == 0 && !sa.cycles && !sa.value);
  init(&a, &sa, 999, 48000); assert(pm_chip_bus_render(&a, l, r, 4, 0, 0));
  assert(!sa.cycles && sa.steps == 4);
  init(&a, &sa, 985248401, 48000);
  for (uint32_t i = 0; i < 720000; ++i) assert(pm_chip_bus_render(&a, l, r, 4, 0, 0));
  assert(sa.cycles == (uint64_t)985248401 * 2880000 / 48000000);
  init(&a, &sa, 1022727273, 48000);
  for (uint32_t i = 0; i < 720000; ++i) assert(pm_chip_bus_render(&a, l, r, 4, 0, 0));
  assert(sa.cycles == (uint64_t)1022727273 * 2880000 / 48000000);
  a.frame = UINT64_MAX; assert(!pm_chip_bus_render(&a, l, r, 1, 0, 0));
  return 0;
}
'''


class ChipBusTests(unittest.TestCase):
    def test_contract(self):
        BUILD.mkdir(exist_ok=True)
        source = BUILD / "chip-bus-test.c"
        executable = BUILD / ("chip-bus-test.exe" if __import__("os").name == "nt" else "chip-bus-test")
        source.write_text(PROGRAM, encoding="utf-8")
        compile_c([source, ROOT / "native/chips/pm_chip.c"], executable, includes=[ROOT])
        subprocess.run([executable], check=True, cwd=ROOT)


if __name__ == "__main__":
    unittest.main()
