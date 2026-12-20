#include "../native/pm.h"
#include <assert.h>
#include <string.h>

static const uint8_t song[] = {
  'P','M','0','1', 120,0, 4,1, 1,1,1,0, 0,0,
  69,0,100,100, 0,0,0,100, 255,0,0,100, 0,0,0,100,
  'b','l','i','p',0,0,0,0,0,0,0,0,0,0,0,0, 5,20,2,
  84,1,100,100, 255,0,0,100
};

int main(void) {
  PM pm, same;
  int16_t a[2048], b[2048];
  int i, heard = 0;
  assert(pm_size() == sizeof(PM));
  assert(pm_init(&pm, song, sizeof(song), 48000, 42));
  assert(pm_init(&same, song, sizeof(song), 48000, 42));
  assert(pm_sfx(&pm, "blip"));
  pm_render(&pm, a, 1024);
  pm_render(&same, b, 1024);
  for (i = 0; i < 256; ++i) if (a[i]) heard = 1;
  assert(heard);
  assert(memcmp(a, b, sizeof(a)) != 0);
  pm_music(&pm, 0);
  pm_render(&pm, a, 16);
  assert(!pm_init(&same, song, 4, 48000, 42));
#ifdef PM_NO_PATCHES
  {
    uint8_t extended[sizeof(song) + 8];
    const uint8_t patch[] = {10,1,255,255,1,0,0,100};
    memcpy(extended, song, sizeof(song));
    extended[3] = '2';
    extended[11] = 1;
    memcpy(extended + sizeof(song), patch, sizeof(patch));
    assert(!pm_init(&same, extended, sizeof(extended), 48000, 42));
  }
#endif
  return 0;
}
