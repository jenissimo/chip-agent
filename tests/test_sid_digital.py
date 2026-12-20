"""Digital SID regression vectors that deliberately inspect its public state."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

from pmusic.host import ROOT
from pmusic.toolchain import compile_c


PROGRAM = r'''
#include <assert.h>
#include <stdint.h>
#include "native/chips/sid/sid.h"

static void put(SidState *s, unsigned a, unsigned v) {
  pm_sid_backend.write(s, (uint16_t)a, (uint8_t)v);
}
static void clocks(SidState *s, unsigned n) {
  int32_t l, r; pm_sid_backend.step(s, n, &l, &r); assert(l == r);
}
int main(void) {
  SidState s;
  uint32_t phase;
  pm_sid_configure(&s, PM_SID_6581, 985248401u);
  /* Reset is silent and begins in release, until a real gate edge. */
  assert(s.voice[0].env == 0 && s.voice[0].state == 2);
  put(&s, 5, 0); put(&s, 6, 0xf0); put(&s, 4, 0x21);
  clocks(&s, 9); assert(s.voice[0].env == 1);
  /* TEST owns accumulator and LFSR while its bit remains set. */
  s.voice[0].phase = 12345; s.voice[0].noise = 1; put(&s, 4, 0x28);
  clocks(&s, 1); assert(s.voice[0].phase == 0 && s.voice[0].noise == 0x7ffff8u);
  /* The noise clock is the rising phase bit 19 edge. */
  put(&s, 0, 1); put(&s, 4, 0x80); s.voice[0].phase = 0x7ffffu; s.voice[0].noise = 0x7ffff8u;
  clocks(&s, 1); assert(s.voice[0].noise != 0x7ffff8u);
  /* OSC3 is raw waveform data, independent of its stopped envelope. */
  s.voice[2].phase = 0x765432u; s.voice[2].env = 0; put(&s, 18, 0x20);
  assert(pm_sid_read(&s, 27) == 0x76);
  /* Voice 1 syncs to the simultaneous MSB edge from voice 3. */
  pm_sid_configure(&s, PM_SID_6581, 985248401u);
  put(&s, 14, 1); put(&s, 4, 2); s.voice[2].phase = 0x7fffffu; s.voice[0].phase = 77;
  clocks(&s, 1); assert(s.voice[0].phase == 0);
  /* Muting removes only the mixer input. Phase and envelope keep moving. */
  pm_sid_configure(&s, PM_SID_6581, 985248401u);
  put(&s, 0, 0xff); put(&s, 1, 0x3f); put(&s, 4, 0x21); put(&s, 24, 15);
  s.voice[0].env = 255; clocks(&s, 1); phase = s.voice[0].phase;
  pm_sid_backend.set_mute(&s, 1); clocks(&s, 1); assert(s.voice[0].phase != phase);
  { int32_t l, r, before; pm_sid_backend.step(&s, 0, &l, &r); before = l;
    pm_sid_backend.step(&s, 0, &l, &r); assert(l == before && l == r); }
  return 0;
}
'''


class SidDigitalTests(unittest.TestCase):
    def test_digital_register_vectors(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / ("sid-digital.exe" if os.name == "nt" else "sid-digital")
            source = Path(directory) / "sid_digital.c"
            source.write_text(PROGRAM)
            compile_c([source, ROOT / "native/chips/sid/sid.c",
                       ROOT / "native/chips/sid/sid_filter.c"], output,
                      includes=[ROOT])
            subprocess.run([output], check=True, cwd=ROOT)


if __name__ == "__main__":
    unittest.main()
