/* Deterministic section director for prepared PM01/PM02 resources. */
#ifndef PROC_MUSIC_DIRECTOR_H
#define PROC_MUSIC_DIRECTOR_H

#include "../pm.h"
#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

enum { PM_DIR_SECTIONS = 8, PM_DIR_EDGES = 32, PM_DIR_PARAMETERS = 8 };

typedef struct PMDirSection {
  PM initial;
  uint32_t resource;
  uint32_t rng;
  uint8_t mask;
} PMDirSection;

typedef struct PMDirEdge {
  uint8_t from, to, parameter, low, high, rising, priority, grid;
  uint32_t min_rows;
  uint8_t latched;
} PMDirEdge;

typedef struct PMDirector {
  PMDirSection sections[PM_DIR_SECTIONS];
  PMDirEdge edges[PM_DIR_EDGES];
  PM active;
  PM outgoing;
  uint64_t frame;
  uint64_t rows;
  uint64_t row_time;
  uint64_t row_denominator;
  uint64_t entered;
  uint32_t sample_rate;
  uint32_t seed;
  uint32_t entered_rows;
  uint16_t master_mask, solo_mask;
  uint8_t parameters[PM_DIR_PARAMETERS];
  uint8_t count, edge_count, current, outgoing_section;
  uint8_t transition, at_boundary, started, configured;
} PMDirector;

size_t pm_dir_size(void);
int pm_dir_init(PMDirector *d, uint32_t rate, uint32_t seed);
int pm_dir_add(PMDirector *d, const uint8_t *blob, size_t bytes, uint32_t mask);
int pm_dir_edge(PMDirector *d, uint32_t from, uint32_t to, uint32_t parameter,
                uint32_t low, uint32_t high, uint32_t rising, uint32_t priority,
                uint32_t min_rows, uint32_t grid);
int pm_dir_start(PMDirector *d);
int pm_dir_set(PMDirector *d, uint32_t parameter, uint32_t value);
int pm_dir_mask(PMDirector *d, uint32_t mask);
void pm_dir_solo(PMDirector *d, uint32_t mask);
uint64_t pm_dir_frame(const PMDirector *d);
uint64_t pm_dir_entered(const PMDirector *d);
uint32_t pm_dir_section(const PMDirector *d);
void pm_dir_render(PMDirector *d, int16_t *stereo, uint32_t frames);
size_t pm_dir_save(const PMDirector *d, uint8_t *out, size_t cap);
int pm_dir_load(PMDirector *d, const uint8_t *in, size_t bytes);

#ifdef __cplusplus
}
#endif
#endif
