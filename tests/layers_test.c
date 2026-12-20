#include <assert.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "native/layers/layers.h"

static const uint8_t bank[] = {
  'P','M','0','1',120,0,4,1,1,1,1,0,0,0,
  69,0,0,100,0,0,0,100,0,0,0,100,0,0,0,100,
  'b','l','i','p',0,0,0,0,0,0,0,0,0,0,0,0,1,2,3,
  84,1,100,100,76,2,80,100,255,0,0,100
};

static void draw(PMEffects *fx, int16_t *pcm, unsigned n, unsigned block) {
  unsigned at = 0;
  while (at < n) { unsigned part = n-at < block ? n-at : block; pm_fx_render(fx, pcm+at*2, part); at += part; }
}

static void setup(PMEffects *fx) {
  assert(pm_fx_init(fx, bank, sizeof(bank), 48000, 17));
  assert(pm_fx_add(fx, 10, 20, 1, 0));
  assert(pm_fx_layer(fx, 0, "blip", 11, 100, -70));
  assert(pm_fx_layer(fx, 0, "blip", 17, 50, 70));
  assert(pm_fx_layer(fx, 0, "blip", 23, 50, 0));
  assert(pm_fx_layer(fx, 0, "blip", 29, 50, 0));
  assert(pm_fx_add(fx, 20, 0, 2, 29));
  assert(pm_fx_layer(fx, 1, "blip", 0, 100, 0));
  assert(pm_fx_layer(fx, 1, "blip", 3, 70, 0));
  assert(pm_fx_layer(fx, 1, "blip", 5, 40, 0));
  assert(pm_fx_layer(fx, 1, "blip", 7, 40, 0));
  assert(pm_fx_add(fx, 5, 0, 1, 0));
  assert(pm_fx_layer(fx, 2, "blip", 1, 100, 0));
  assert(pm_fx_layer(fx, 2, "blip", 2, 100, 0));
  assert(pm_fx_layer(fx, 2, "blip", 3, 100, 0));
  assert(pm_fx_layer(fx, 2, "blip", 4, 100, 0));
  /* This single high-priority layer leaves three slots beside a four-layer
     victim: a useful guard against partial eviction and slot-array overflow. */
  assert(pm_fx_add(fx, 25, 0, 1, 0));
  assert(pm_fx_layer(fx, 3, "blip", 0, 100, 0));
  assert(pm_fx_start(fx));
}

int main(int argc, char **argv) {
  PMEffects a, b; int16_t x[200], y[200]; uint8_t *image; size_t bytes; unsigned i, active = 0;
  uint32_t left = 0, right = 0;
  if (argc == 2 && !strcmp(argv[1], "--bench")) {
    clock_t start; int16_t pcm[256];
    setup(&a); assert(pm_fx_play(&a, 1, 100, 0)); assert(pm_fx_play(&a, 1, 100, 0));
    start = clock(); for (i = 0; i < 10000; ++i) pm_fx_render(&a, pcm, 128);
    printf("1,280,000 frames / 8 layers: %.3f ms\n", 1000.0*(clock()-start)/CLOCKS_PER_SEC);
    return 0;
  }
  setup(&a); setup(&b);
  assert(pm_fx_play(&a, 0, 100, 0));
  assert(!pm_fx_play(&a, 0, 100, 0));
  draw(&a, x, 10, 10); for (i=0;i<20;++i) assert(!x[i]);
  draw(&a, x, 6, 6);
  for (i=0;i<6;++i) { left += x[i*2] < 0 ? -x[i*2] : x[i*2]; right += x[i*2+1] < 0 ? -x[i*2+1] : x[i*2+1]; }
  assert(left > right * 3);
  assert(pm_fx_play(&a, 2, 100, 0));
  assert(pm_fx_play(&a, 1, 100, 0));
  for (i=0;i<PM_FX_INSTANCES;++i) if (a.instance[i].state) { assert(a.instance[i].definition!=2); if(a.instance[i].definition==1) ++active; }
  assert(active==4); draw(&a,x,100,7); for(i=0;i<100 && !x[i*2] && !x[i*2+1];++i){} assert(i!=100);
  assert(pm_fx_stop(&a,1)); draw(&a,x,100,13);
  setup(&a); assert(pm_fx_play(&a,0,100,0)); assert(pm_fx_play(&a,3,100,0));
  assert(pm_fx_play(&a,1,100,0)); active=0;
  for (i=0;i<PM_FX_INSTANCES;++i) if (a.instance[i].state) {
    assert(a.instance[i].definition!=0); if (a.instance[i].definition==1) ++active;
  }
  assert(active==4);
  setup(&a); setup(&b); assert(pm_fx_play(&a,0,100,0)); draw(&a,x,13,13);
  bytes=pm_fx_save(&a,0,0); image=malloc(bytes); assert(bytes && image && pm_fx_save(&a,image,bytes)==bytes);
  assert(pm_fx_load(&b,image,bytes)); draw(&a,x,100,100); draw(&b,y,100,7); assert(!memcmp(x,y,sizeof(x)));
  setup(&a); setup(&b); assert(pm_fx_play(&a,1,100,0)); draw(&a,x,17,5);
  assert(pm_fx_save(&a,image,bytes)==bytes && pm_fx_load(&b,image,bytes));
  draw(&a,x,100,100); draw(&b,y,100,7); assert(!memcmp(x,y,sizeof(x)));
  setup(&a); setup(&b); assert(pm_fx_play(&a,1,100,0)); draw(&a,x,11,11); assert(pm_fx_stop(&a,1));
  assert(pm_fx_save(&a,image,bytes)==bytes && pm_fx_load(&b,image,bytes));
  draw(&a,x,100,13); draw(&b,y,100,9); assert(!memcmp(x,y,sizeof(x)));
  for(i=0;i<bytes;++i){image[i]^=1;assert(!pm_fx_load(&b,image,bytes));image[i]^=1;}
  pm_fx_mask(&a,0); draw(&a,x,100,25); for(i=0;i<200;++i)assert(!x[i]); free(image); return 0;
}
