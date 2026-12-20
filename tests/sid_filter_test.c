#include <assert.h>
#include <stdint.h>
#include "native/chips/sid/sid_filter.h"

enum { SID_6581 = 6581, SID_8580 = 8580 };

/* RMS of a 3.15 kHz sine through the 8580 LP at FC=512 (~3149 Hz). */
#include <math.h>
static double response(unsigned cutoff, unsigned resonance, unsigned mode) {
  SidFilter f;
  unsigned i;
  double power = 0;
  sid_filter_init(&f, SID_8580, 985248401u);
  sid_filter_write(&f, 21, cutoff & 7);
  sid_filter_write(&f, 22, cutoff >> 3);
  sid_filter_write(&f, 23, (resonance << 4) | 1);
  sid_filter_write(&f, 24, mode | 15);
  for (i = 0; i < 60000; ++i) {
    int x = (int)(6000 * sin(6.28318530718 * i * 3150 / 985248.401));
    double y = sid_filter_tick(&f, x, 0, 0);
    if (i >= 20000) power += y * y;
  }
  return sqrt(power / 40000);
}

int main(void) {
  double lp = response(512, 0, 16);
  assert(lp > 1300 && lp < 1500);
  assert(response(512, 15, 16) > lp * 3.8);
  assert(response(64, 0, 16) < lp / 30);
  assert(response(64, 0, 64) > lp * 0.95);
  assert(response(512, 0, 32) > response(64, 0, 32) * 5);
  SidFilter a, b;
  int i, sample;
  sid_filter_init(&a, SID_6581, 985248401u);
  assert(sid_filter_tick(&a, 32000, 0, 0) == 0);
  sid_filter_write(&a, 24, 15);
  assert(sid_filter_tick(&a, 30000, 0, 0) == 10000);
  sid_filter_init(&a, SID_6581, 985248401u);
  sid_filter_init(&b, SID_8580, 985248401u);
  sid_filter_write(&a, 21, 7); sid_filter_write(&b, 21, 7);
  sid_filter_write(&a, 22, 64); sid_filter_write(&b, 22, 64);
  assert(a.coefficient < b.coefficient);
  sid_filter_write(&a, 22, 255); sid_filter_write(&b, 22, 255);
  assert(a.coefficient <= 6144 && b.coefficient <= 6144);
  sid_filter_init(&a, SID_6581, 985248401u);
  sid_filter_write(&a, 24, 0x8f);
  assert(sid_filter_tick(&a, 0, 0, 30000) == 0);
  sid_filter_write(&a, 23, 4); sid_filter_write(&a, 24, 0x9f);
  sid_filter_write(&a, 22, 255);
  sample = 0;
  for (i = 0; i != 2000; ++i) sample |= sid_filter_tick(&a, 0, 0, 30000);
  assert(sample != 0);
  sid_filter_init(&a, SID_8580, 985248401u);
  sid_filter_write(&a, 21, 7); sid_filter_write(&a, 22, 255);
  sid_filter_write(&a, 23, 0xf7); sid_filter_write(&a, 24, 0x7f);
  for (i = 0; i != 20000; ++i) {
    sample = sid_filter_tick(&a, 32767, -32768, 32767);
    assert(sample >= -32768 && sample <= 32767);
  }
  assert(a.lp >= -268435456 && a.lp <= 268435456);
  assert(a.bp >= -268435456 && a.bp <= 268435456);
  return 0;
}
