#define _CRT_SECURE_NO_WARNINGS
#include "native/director/director.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

static unsigned char *read_file(const char *path, size_t *size) {
  FILE *f = fopen(path, "rb");
  long end;
  unsigned char *p;
  assert(f);
  assert(!fseek(f, 0, SEEK_END));
  end = ftell(f);
  assert(end > 0);
  assert(!fseek(f, 0, SEEK_SET));
  p = malloc((size_t)end);
  assert(p);
  assert(fread(p, 1, (size_t)end, f) == (size_t)end);
  fclose(f);
  *size = (size_t)end;
  return p;
}

static void setup(PMDirector *d, const unsigned char *a, size_t as,
                  const unsigned char *b, size_t bs) {
  assert(pm_dir_init(d, 48000, 71));
  assert(pm_dir_add(d, a, as, 255));
  assert(pm_dir_add(d, b, bs, 255));
  assert(pm_dir_edge(d, 0, 1, 0, 20, 60, 1, 9, 0, 1));
  assert(pm_dir_edge(d, 1, 0, 0, 20, 60, 0, 2, 1, 4));
  assert(pm_dir_start(d));
}

static void test_transition(PMDirector *d, const unsigned char *a, size_t as,
                            const unsigned char *b, size_t bs) {
  PM expected, old;
  int16_t pcm[128 * 2];
  int16_t expected_pcm[128 * 2], old_pcm[128 * 2];
  unsigned i, negative = 0;
  assert(d->sections[1].rng == 71u + 0x9e3779b9u);
  assert(pm_dir_set(d, 0, 80));
  pm_dir_render(d, pcm, 128);
  assert(pm_dir_section(d) == 1 && pm_dir_entered(d) == 0);
  assert(pm_init(&expected, b, bs, 48000, 71u + 0x9e3779b9u));
  assert(pm_init(&old, a, as, 48000, 71));
  pm_render(&expected, expected_pcm, 128);
  pm_render(&old, old_pcm, 128);
  assert(d->active.rng == expected.rng);
  assert(d->active.music_time == expected.music_time);
  assert(d->active.order == expected.order && d->active.row == expected.row);
  assert(!memcmp(d->active.music, expected.music, sizeof(expected.music)));
  for (i = 0; i < 128; ++i) {
    int32_t fade = 128 - (int32_t)i;
    int16_t mixed = (int16_t)(((int32_t)old_pcm[2 * i] * fade +
                               (int32_t)expected_pcm[2 * i] * (128 - fade)) /
                              128);
    if (mixed < 0) {
      assert(pcm[2 * i] == mixed);
      negative = 1;
    }
  }
  assert(negative);
  assert(pm_dir_frame(d) == 128);
  assert(!pm_dir_set(d, 8, 1));
  assert(!pm_dir_mask(d, 256));
  pm_dir_solo(d, 0);
  pm_dir_render(d, pcm, 64);
  for (i = 0; i < 128; ++i)
    assert(!pcm[i]);
  pm_dir_solo(d, 255);
}

static void test_partition(const unsigned char *a, size_t as,
                           const unsigned char *b, size_t bs) {
  PMDirector one, pieces;
  int16_t x[19000 * 2], y[19000 * 2];
  unsigned at = 0;
  setup(&one, a, as, b, bs);
  setup(&pieces, a, as, b, bs);
  assert(pm_dir_set(&one, 0, 80));
  assert(pm_dir_set(&pieces, 0, 80));
  pm_dir_render(&one, x, 19000);
  while (at < 19000) {
    unsigned n = at % 3 == 0 ? 127 : at % 3 == 1 ? 17 : 1024;
    if (n > 19000 - at)
      n = 19000 - at;
    pm_dir_render(&pieces, y + 2 * at, n);
    at += n;
  }
  assert(!memcmp(x, y, sizeof(x)));
}

static void test_hysteresis(const unsigned char *a, size_t as,
                            const unsigned char *b, size_t bs) {
  PMDirector d;
  int16_t scratch[6000 * 2];
  assert(pm_dir_init(&d, 48000, 10));
  assert(pm_dir_add(&d, a, as, 255) && pm_dir_add(&d, b, bs, 255));
  /* The trigger waits until phrase row four. A brief reset cancels it. */
  assert(pm_dir_edge(&d, 0, 1, 0, 20, 60, 1, 2, 1, 4));
  assert(pm_dir_start(&d) && pm_dir_set(&d, 0, 80));
  pm_dir_render(&d, scratch, 6000);
  assert(pm_dir_section(&d) == 0);
  assert(pm_dir_set(&d, 0, 0));
  pm_dir_render(&d, scratch, 18000);
  assert(pm_dir_section(&d) == 0);
  /* Falling below high but staying above low retains the hysteresis latch. */
  assert(pm_dir_set(&d, 0, 80));
  assert(pm_dir_set(&d, 0, 50));
  pm_dir_render(&d, scratch, 6000);
  assert(pm_dir_section(&d) == 1 && pm_dir_entered(&d) == 24000);
}

static void test_snapshot(const unsigned char *a, size_t as,
                          const unsigned char *b, size_t bs) {
  PMDirector a_dir, b_dir, stable;
  int16_t x[2048], y[2048];
  size_t bytes, i;
  unsigned char *image;
  setup(&a_dir, a, as, b, bs);
  setup(&b_dir, a, as, b, bs);
  assert(pm_dir_set(&a_dir, 0, 80));
  pm_dir_render(&a_dir, x, 37);
  bytes = pm_dir_save(&a_dir, NULL, 0);
  assert(bytes > 32);
  image = malloc(bytes);
  assert(image && pm_dir_save(&a_dir, image, bytes) == bytes);
  assert(pm_dir_load(&b_dir, image, bytes));
  pm_dir_render(&a_dir, x, 1024);
  pm_dir_render(&b_dir, y, 1024);
  assert(!memcmp(x, y, sizeof(x)));
  stable = b_dir;
  for (i = 0; i < bytes; ++i) {
    image[i] ^= 1;
    assert(!pm_dir_load(&b_dir, image, bytes));
    assert(!memcmp(&b_dir, &stable, sizeof(b_dir)));
    image[i] ^= 1;
  }
  free(image);
}

static void benchmark(const unsigned char *a, size_t as, const unsigned char *b,
                      size_t bs) {
  PMDirector d;
  int16_t pcm[256];
  clock_t start, end;
  unsigned i;
  setup(&d, a, as, b, bs);
  start = clock();
  for (i = 0; i < 10000; ++i)
    pm_dir_render(&d, pcm, 128);
  end = clock();
  printf("%lu\n", (unsigned long)((end - start) * 1000 / CLOCKS_PER_SEC));
}

int main(int argc, char **argv) {
  size_t as, bs;
  unsigned char *a, *b;
  PMDirector d;
  assert((argc == 3 || argc == 4) && pm_dir_size() == sizeof(d));
  a = read_file(argv[1], &as);
  b = read_file(argv[2], &bs);
  if (argc == 4) {
    benchmark(a, as, b, bs);
    free(a);
    free(b);
    return 0;
  }
  setup(&d, a, as, b, bs);
  test_transition(&d, a, as, b, bs);
  test_partition(a, as, b, bs);
  test_hysteresis(a, as, b, bs);
  test_snapshot(a, as, b, bs);
  free(a);
  free(b);
  return 0;
}
