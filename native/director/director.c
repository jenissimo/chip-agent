#include "director.h"

#include "../pm_state.h"

#include <limits.h>
#include <string.h>

enum { PM_DIR_FADE = 128, PM_DIR_MAGIC = 0x31524944u };

typedef struct PMDirCodec {
  const uint8_t *in;
  uint8_t *out;
  size_t at, limit;
  int ok;
} PMDirCodec;

static uint32_t pm_dir_hash_bytes(uint32_t value, const void *data,
                                  size_t size) {
  const uint8_t *bytes = data;
  while (size--)
    value = (value ^ *bytes++) * 16777619u;
  return value;
}

static uint32_t pm_dir_signature(const PMDirector *d) {
  uint32_t value = 2166136261u;
  uint8_t i;
  for (i = 0; i < d->count; ++i) {
    value = pm_dir_hash_bytes(value, &d->sections[i].resource, sizeof(value));
    value = pm_dir_hash_bytes(value, &d->sections[i].mask, 1);
  }
  for (i = 0; i < d->edge_count; ++i)
    value =
        pm_dir_hash_bytes(value, &d->edges[i], offsetof(PMDirEdge, latched));
  return value;
}

static uint64_t pm_dir_grid_time(const PMDirector *d) {
  return (uint64_t)d->sections[0].initial.bpm * 4u;
}

static uint32_t pm_dir_seed(const PMDirector *d, uint8_t section) {
  return d->seed + (uint32_t)section * 0x9e3779b9u;
}

static int pm_dir_grid_valid(uint32_t grid) {
  return grid == 1 || grid == 4 || grid == 16 || grid == 64;
}

static void pm_dir_latches(PMDirector *d) {
  uint8_t i;
  for (i = 0; i < d->edge_count; ++i) {
    PMDirEdge *edge = &d->edges[i];
    uint8_t value = d->parameters[edge->parameter];
    if (edge->rising) {
      if (value >= edge->high)
        edge->latched = 1;
      else if (value <= edge->low)
        edge->latched = 0;
    } else {
      if (value <= edge->low)
        edge->latched = 1;
      else if (value >= edge->high)
        edge->latched = 0;
    }
  }
}

static void pm_dir_switch(PMDirector *d, uint8_t target) {
  d->sections[d->current].rng = d->active.rng;
  d->outgoing = d->active;
  d->outgoing_section = d->current;
  d->current = target;
  d->active = d->sections[target].initial;
  pm_restart(&d->active, d->sections[target].rng);
  d->active.music_time = d->row_time;
  d->transition = PM_DIR_FADE;
  d->entered = d->frame;
  d->entered_rows = 0;
}

static void pm_dir_choose(PMDirector *d) {
  uint8_t i, chosen = PM_DIR_EDGES;
  if (!d->at_boundary || d->transition)
    return;
  pm_dir_latches(d);
  for (i = 0; i < d->edge_count; ++i) {
    const PMDirEdge *edge = &d->edges[i];
    if (!edge->latched || edge->from != d->current ||
        d->entered_rows < edge->min_rows || d->rows % edge->grid)
      continue;
    if (chosen == PM_DIR_EDGES || edge->priority > d->edges[chosen].priority)
      chosen = i;
  }
  if (chosen != PM_DIR_EDGES)
    pm_dir_switch(d, d->edges[chosen].to);
}

static int16_t pm_dir_clip(int32_t value) {
  return value < -32768 ? -32768 : value > 32767 ? 32767 : (int16_t)value;
}

static uint16_t pm_dir_output_mask(const PMDirector *d, uint8_t section_mask) {
  uint16_t music = (uint16_t)(section_mask & d->master_mask & d->solo_mask);
  return (uint16_t)(music | (music ? PM_MASK_SFX : 0));
}

size_t pm_dir_size(void) { return sizeof(PMDirector); }

int pm_dir_init(PMDirector *d, uint32_t rate, uint32_t seed) {
  if (!d || rate < 1000)
    return 0;
  memset(d, 0, sizeof(*d));
  d->sample_rate = rate;
  d->seed = seed ? seed : 0x6d2b79f5u;
  d->master_mask = 255;
  d->solo_mask = 255;
  d->at_boundary = 1;
  return 1;
}

int pm_dir_add(PMDirector *d, const uint8_t *blob, size_t bytes,
               uint32_t mask) {
  PM player;
  PMDirSection *section;
  if (!d || d->configured || d->count >= PM_DIR_SECTIONS || mask > 255 ||
      !pm_init(&player, blob, bytes, d->sample_rate,
               d->seed + (uint32_t)d->count * 0x9e3779b9u))
    return 0;
  if (d->count && player.bpm != d->sections[0].initial.bpm)
    return 0;
  section = &d->sections[d->count];
  section->initial = player;
  section->resource = pm_resource_id(blob, bytes);
  /* pm_init starts the first row; retain its pre-row seed for re-entry. */
  section->rng = pm_dir_seed(d, d->count);
  section->mask = (uint8_t)mask;
  ++d->count;
  return 1;
}

int pm_dir_edge(PMDirector *d, uint32_t from, uint32_t to, uint32_t parameter,
                uint32_t low, uint32_t high, uint32_t rising, uint32_t priority,
                uint32_t min_rows, uint32_t grid) {
  PMDirEdge *edge;
  if (!d || d->configured || d->edge_count >= PM_DIR_EDGES ||
      from >= d->count || to >= d->count || from == to ||
      parameter >= PM_DIR_PARAMETERS || low >= high || high > 100 ||
      rising > 1 || priority > 255 || !pm_dir_grid_valid(grid))
    return 0;
  edge = &d->edges[d->edge_count++];
  edge->from = (uint8_t)from;
  edge->to = (uint8_t)to;
  edge->parameter = (uint8_t)parameter;
  edge->low = (uint8_t)low;
  edge->high = (uint8_t)high;
  edge->rising = (uint8_t)rising;
  edge->priority = (uint8_t)priority;
  edge->grid = (uint8_t)grid;
  edge->min_rows = min_rows;
  edge->latched = 0;
  return 1;
}

int pm_dir_start(PMDirector *d) {
  uint8_t i;
  if (!d || d->configured || !d->count)
    return 0;
  for (i = 0; i < d->count; ++i)
    d->sections[i].rng = pm_dir_seed(d, i);
  d->configured = 1;
  d->started = 1;
  d->current = 0;
  d->active = d->sections[0].initial;
  d->frame = d->rows = d->row_time = d->entered = d->entered_rows = 0;
  d->row_denominator = (uint64_t)d->sample_rate * 60u;
  d->transition = 0;
  d->at_boundary = 1;
  return 1;
}

int pm_dir_set(PMDirector *d, uint32_t parameter, uint32_t value) {
  if (!d || !d->started || parameter >= PM_DIR_PARAMETERS || value > 100)
    return 0;
  d->parameters[parameter] = (uint8_t)value;
  pm_dir_latches(d);
  return 1;
}

int pm_dir_mask(PMDirector *d, uint32_t mask) {
  if (!d || !d->started || mask > 255)
    return 0;
  d->master_mask = (uint16_t)mask;
  return 1;
}

void pm_dir_solo(PMDirector *d, uint32_t mask) {
  if (d)
    d->solo_mask = (uint16_t)(mask & 255u);
}

uint64_t pm_dir_frame(const PMDirector *d) { return d ? d->frame : 0; }
uint64_t pm_dir_entered(const PMDirector *d) { return d ? d->entered : 0; }
uint32_t pm_dir_section(const PMDirector *d) {
  return d && d->started ? d->current : UINT32_MAX;
}

void pm_dir_render(PMDirector *d, int16_t *stereo, uint32_t frames) {
  if (!stereo)
    return;
  if (!d || !d->started) {
    memset(stereo, 0, (size_t)frames * 2u * sizeof(*stereo));
    return;
  }
  while (frames) {
    uint32_t span, until_row;
    uint64_t remaining;
    uint16_t current_mask;
    pm_dir_choose(d);
    current_mask = pm_dir_output_mask(d, d->sections[d->current].mask);
    remaining = d->row_denominator - d->row_time;
    until_row = (uint32_t)((remaining + pm_dir_grid_time(d) - 1u) /
                           pm_dir_grid_time(d));
    if (d->transition) {
      int16_t old[PM_DIR_FADE * 2], now[PM_DIR_FADE * 2];
      uint16_t old_mask =
          pm_dir_output_mask(d, d->sections[d->outgoing_section].mask);
      uint32_t i;
      span = frames < d->transition ? frames : d->transition;
      if (span > until_row)
        span = until_row;
      pm_mask(&d->outgoing, old_mask);
      pm_mask(&d->active, current_mask);
      pm_render(&d->outgoing, old, span);
      pm_render(&d->active, now, span);
      for (i = 0; i < span; ++i) {
        int32_t fade = (int32_t)d->transition - (int32_t)i;
        stereo[i * 2] =
            pm_dir_clip(((int32_t)old[i * 2] * fade +
                         (int32_t)now[i * 2] * (PM_DIR_FADE - fade)) /
                        PM_DIR_FADE);
        stereo[i * 2 + 1] =
            pm_dir_clip(((int32_t)old[i * 2 + 1] * fade +
                         (int32_t)now[i * 2 + 1] * (PM_DIR_FADE - fade)) /
                        PM_DIR_FADE);
      }
      d->transition = (uint8_t)(d->transition - span);
      if (!d->transition)
        memset(&d->outgoing, 0, sizeof(d->outgoing));
    } else {
      span = frames < until_row ? frames : until_row;
      pm_mask(&d->active, current_mask);
      pm_render(&d->active, stereo, span);
    }
    d->at_boundary = 0;
    d->row_time += (uint64_t)span * pm_dir_grid_time(d);
    if (d->row_time >= d->row_denominator) {
      d->row_time -= d->row_denominator;
      ++d->rows;
      ++d->entered_rows;
      d->at_boundary = 1;
    }
    if (UINT64_MAX - d->frame < span)
      d->frame = UINT64_MAX;
    else
      d->frame += span;
    stereo += span * 2;
    frames -= span;
  }
}

static void pm_dir_put(PMDirCodec *c, uint64_t value, unsigned width) {
  unsigned i;
  if (!c->ok || c->at > c->limit || width > c->limit - c->at) {
    c->ok = 0;
    return;
  }
  if (c->in) {
    value = 0;
    for (i = 0; i < width; ++i)
      value |= (uint64_t)c->in[c->at + i] << (8u * i);
  } else if (c->out) {
    for (i = 0; i < width; ++i)
      c->out[c->at + i] = (uint8_t)(value >> (8u * i));
  }
  c->at += width;
}

static uint64_t pm_dir_get(PMDirCodec *c, unsigned width) {
  uint64_t value = 0;
  unsigned i;
  if (!c->ok || !c->in || c->at > c->limit || width > c->limit - c->at) {
    c->ok = 0;
    return 0;
  }
  for (i = 0; i < width; ++i)
    value |= (uint64_t)c->in[c->at + i] << (8u * i);
  c->at += width;
  return value;
}

static size_t pm_dir_state_size(const PMDirector *d) {
  uint8_t i;
  size_t total;
  if (!d || !d->started)
    return 0;
  total = 64u + d->edge_count;
  for (i = 0; i < d->count; ++i)
    total += 4;
  total += 4 + pm_state_save(&d->active, NULL, 0);
  if (d->transition)
    total += 4 + pm_state_save(&d->outgoing, NULL, 0);
  return total + 4;
}

size_t pm_dir_save(const PMDirector *d, uint8_t *out, size_t cap) {
  PMDirCodec c;
  uint8_t i;
  size_t need = pm_dir_state_size(d);
  if (!need)
    return 0;
  if (!out)
    return need;
  if (cap < need)
    return 0;
  c.in = NULL;
  c.out = out;
  c.at = 0;
  c.limit = need;
  c.ok = 1;
  pm_dir_put(&c, PM_DIR_MAGIC, 4);
  pm_dir_put(&c, pm_dir_signature(d), 4);
  pm_dir_put(&c, d->sample_rate, 4);
  pm_dir_put(&c, d->count, 1);
  pm_dir_put(&c, d->edge_count, 1);
  pm_dir_put(&c, d->current, 1);
  pm_dir_put(&c, d->outgoing_section, 1);
  pm_dir_put(&c, d->transition, 1);
  pm_dir_put(&c, d->at_boundary, 1);
  pm_dir_put(&c, d->master_mask, 1);
  pm_dir_put(&c, d->solo_mask, 1);
  pm_dir_put(&c, d->frame, 8);
  pm_dir_put(&c, d->entered, 8);
  pm_dir_put(&c, d->rows, 8);
  pm_dir_put(&c, d->row_time, 8);
  pm_dir_put(&c, d->entered_rows, 4);
  for (i = 0; i < PM_DIR_PARAMETERS; ++i)
    pm_dir_put(&c, d->parameters[i], 1);
  for (i = 0; i < d->edge_count; ++i)
    pm_dir_put(&c, d->edges[i].latched, 1);
  for (i = 0; i < d->count; ++i)
    pm_dir_put(&c, d->sections[i].rng, 4);
  {
    size_t bytes = pm_state_save(&d->active, NULL, 0);
    pm_dir_put(&c, bytes, 4);
    if (!c.ok || bytes > c.limit - c.at ||
        pm_state_save(&d->active, c.out + c.at, bytes) != bytes)
      return 0;
    c.at += bytes;
  }
  if (d->transition) {
    size_t bytes = pm_state_save(&d->outgoing, NULL, 0);
    pm_dir_put(&c, bytes, 4);
    if (!c.ok || bytes > c.limit - c.at ||
        pm_state_save(&d->outgoing, c.out + c.at, bytes) != bytes)
      return 0;
    c.at += bytes;
  }
  if (!c.ok || c.at + 4 != need)
    return 0;
  pm_dir_put(&c, pm_resource_id(out, c.at), 4);
  return c.ok && c.at == need ? need : 0;
}

int pm_dir_load(PMDirector *d, const uint8_t *in, size_t bytes) {
  PMDirCodec c;
  PM active, outgoing;
  uint32_t rng[PM_DIR_SECTIONS];
  uint8_t parameters[PM_DIR_PARAMETERS], latches[PM_DIR_EDGES];
  uint64_t frame, entered, rows, row_time;
  uint32_t entered_rows;
  uint8_t count, edges, current, outgoing_section, transition, boundary, master,
      solo, i;
  if (!d || !d->started || !in || bytes < 68)
    return 0;
  c.in = in;
  c.out = NULL;
  c.at = 0;
  c.limit = bytes;
  c.ok = 1;
  if (pm_dir_get(&c, 4) != PM_DIR_MAGIC ||
      pm_dir_get(&c, 4) != pm_dir_signature(d) ||
      pm_dir_get(&c, 4) != d->sample_rate)
    return 0;
  count = (uint8_t)pm_dir_get(&c, 1);
  edges = (uint8_t)pm_dir_get(&c, 1);
  current = (uint8_t)pm_dir_get(&c, 1);
  outgoing_section = (uint8_t)pm_dir_get(&c, 1);
  transition = (uint8_t)pm_dir_get(&c, 1);
  boundary = (uint8_t)pm_dir_get(&c, 1);
  master = (uint8_t)pm_dir_get(&c, 1);
  solo = (uint8_t)pm_dir_get(&c, 1);
  frame = pm_dir_get(&c, 8);
  entered = pm_dir_get(&c, 8);
  rows = pm_dir_get(&c, 8);
  row_time = pm_dir_get(&c, 8);
  entered_rows = (uint32_t)pm_dir_get(&c, 4);
  if (!c.ok || count != d->count || edges != d->edge_count ||
      current >= count || outgoing_section >= count ||
      transition > PM_DIR_FADE || boundary > 1 ||
      row_time >= d->row_denominator || entered > frame)
    return 0;
  for (i = 0; i < PM_DIR_PARAMETERS; ++i)
    parameters[i] = (uint8_t)pm_dir_get(&c, 1);
  for (i = 0; i < edges; ++i)
    latches[i] = (uint8_t)pm_dir_get(&c, 1);
  for (i = 0; i < count; ++i)
    rng[i] = (uint32_t)pm_dir_get(&c, 4);
  {
    size_t size = (size_t)pm_dir_get(&c, 4);
    active = d->sections[current].initial;
    if (!c.ok || size > c.limit - c.at ||
        !pm_state_load(&active, c.in + c.at, size))
      return 0;
    c.at += size;
  }
  if (transition) {
    size_t size = (size_t)pm_dir_get(&c, 4);
    outgoing = d->sections[outgoing_section].initial;
    if (!c.ok || size > c.limit - c.at ||
        !pm_state_load(&outgoing, c.in + c.at, size))
      return 0;
    c.at += size;
  }
  if (!c.ok || c.at + 4 != bytes ||
      pm_dir_get(&c, 4) != pm_resource_id(in, bytes - 4))
    return 0;
  for (i = 0; i < PM_DIR_PARAMETERS; ++i)
    if (parameters[i] > 100)
      return 0;
  for (i = 0; i < count; ++i)
    if (!rng[i])
      return 0;
  for (i = 0; i < edges; ++i)
    if (latches[i] > 1)
      return 0;
  for (i = 0; i < count; ++i)
    d->sections[i].rng = rng[i];
  d->active = active;
  if (transition)
    d->outgoing = outgoing;
  d->frame = frame;
  d->entered = entered;
  d->rows = rows;
  d->row_time = row_time;
  d->entered_rows = entered_rows;
  d->current = current;
  d->outgoing_section = outgoing_section;
  d->transition = transition;
  d->at_boundary = boundary;
  d->master_mask = master;
  d->solo_mask = solo;
  memcpy(d->parameters, parameters, sizeof(parameters));
  for (i = 0; i < edges; ++i)
    d->edges[i].latched = latches[i];
  return 1;
}
