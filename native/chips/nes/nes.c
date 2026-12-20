#include "nes.h"

#include <string.h>

static const uint8_t length_table[32] = {
    10, 254, 20, 2,  40, 4,  80, 6,  160, 8,  60, 10, 14, 12, 26, 14,
    12, 16,  24, 18, 48, 20, 96, 22, 192, 24, 72, 26, 16, 28, 32, 30};
static const uint16_t noise_period[16] = {
    4, 8, 16, 32, 64, 96, 128, 160, 202, 254, 380, 508, 762, 1016, 2034, 4068};
static const uint16_t dmc_period[16] = {428, 380, 340, 320, 286, 254, 226, 214,
                                        190, 160, 142, 128, 106, 85,  72,  54};
static const uint8_t duty_bits[4] = {0x40, 0x60, 0x78, 0x9f};
static const uint8_t triangle_bits[32] = {
    15, 14, 13, 12, 11, 10, 9, 8, 7, 6, 5,  4,  3,  2,  1,  0,
    0,  1,  2,  3,  4,  5,  6, 7, 8, 9, 10, 11, 12, 13, 14, 15};

static uint8_t pulse_sweep_target(const NESPulse *p, unsigned which,
                                  uint16_t *out) {
  uint16_t change = (uint16_t)(p->timer >> p->sweep_shift), target;
  if (p->sweep_negate)
    target = (uint16_t)(p->timer - change - (which == 0));
  else
    target = (uint16_t)(p->timer + change);
  *out = target;
  return target <= 0x7ff && p->timer >= 8;
}

static void envelope(uint8_t *value, uint8_t *divider, uint8_t *start,
                     uint8_t loop, uint8_t volume) {
  if (*start) {
    *start = 0;
    *value = 15;
    *divider = volume;
  } else if (*divider)
    --*divider;
  else {
    *divider = volume;
    if (*value)
      --*value;
    else if (loop)
      *value = 15;
  }
}

static void quarter(NESState *n) {
  unsigned i;
  for (i = 0; i != 2; ++i)
    envelope(&n->pulse[i].envelope, &n->pulse[i].env_divider,
             &n->pulse[i].env_start, n->pulse[i].loop, n->pulse[i].volume);
  envelope(&n->noise.envelope, &n->noise.env_divider, &n->noise.env_start,
           n->noise.loop, n->noise.volume);
  if (n->triangle.linear_reload_flag)
    n->triangle.linear = n->triangle.linear_reload;
  else if (n->triangle.linear)
    --n->triangle.linear;
  if (!n->triangle.linear_control)
    n->triangle.linear_reload_flag = 0;
}

static void half(NESState *n) {
  unsigned i;
  for (i = 0; i != 2; ++i) {
    NESPulse *p = &n->pulse[i];
    uint16_t target;
    if (!p->loop && p->length)
      --p->length;
    if (p->sweep_divider)
      --p->sweep_divider;
    else {
      if (p->sweep && p->sweep_shift && pulse_sweep_target(p, i, &target))
        p->timer = target;
      p->sweep_divider = p->sweep_period;
    }
    if (p->sweep_reload) {
      p->sweep_reload = 0;
      p->sweep_divider = p->sweep_period;
    }
  }
  if (!n->triangle.linear_control && n->triangle.length)
    --n->triangle.length;
  if (!n->noise.loop && n->noise.length)
    --n->noise.length;
}

static uint8_t rom(const NESState *n, uint16_t address) {
  size_t index = (size_t)(address - PM_NES_DPCM_BASE);
  return n->memory && index < n->memory_size ? n->memory[index] : 0;
}
static void dmc_fill(NESState *n) {
  NESDMC *d = &n->dmc;
  if (d->sample_full || !d->bytes)
    return;
  d->sample = rom(n, d->address);
  d->sample_full = 1;
  ++d->address;
  if (!d->address)
    d->address = 0x8000;
  if (!--d->bytes) {
    if (d->control & 0x40) {
      d->address = (uint16_t)(0xc000u + ((uint16_t)n->dmc_address << 6));
      d->bytes = (uint16_t)((uint16_t)n->dmc_length * 16 + 1);
    } else if (d->control & 0x80)
      d->irq = 1;
  }
}
static void dmc_begin(NESState *n) {
  n->dmc.address = (uint16_t)(0xc000u + ((uint16_t)n->dmc_address << 6));
  n->dmc.bytes = (uint16_t)((uint16_t)n->dmc_length * 16 + 1);
}

static void dmc_clock(NESState *n) {
  NESDMC *d = &n->dmc;
  if (d->count) {
    --d->count;
    return;
  }
  d->count = dmc_period[d->control & 15] - 1;
  if (!d->bits) {
    if (d->sample_full) {
      d->silence = 0;
      d->shift = d->sample;
      d->sample_full = 0;
      d->bits = 8;
    } else
      d->silence = 1;
  }
  if (!d->silence) {
    if (d->shift & 1) {
      if (d->output <= 125)
        d->output += 2;
    } else if (d->output >= 2)
      d->output -= 2;
  }
  if (d->bits) {
    d->shift >>= 1;
    --d->bits;
  }
  dmc_fill(n);
}

static void cycle(NESState *n) {
  unsigned i;
  if (!(n->frame_cycle & 1))
    for (i = 0; i != 2; ++i) {
      NESPulse *p = &n->pulse[i];
      if (p->count)
        --p->count;
      else {
        p->count = p->timer;
        p->phase = (uint8_t)((p->phase + 1) & 7);
      }
    }
  {
    NESTriangle *t = &n->triangle;
    if (t->count)
      --t->count;
    else {
      t->count = t->timer;
      if (t->length && t->linear)
        t->phase = (uint8_t)((t->phase + 1) & 31);
    }
  }
  if (n->noise.count)
    --n->noise.count;
  else {
    uint16_t bit = (uint16_t)((n->noise.shift ^
                               (n->noise.shift >> (n->noise.mode ? 6 : 1))) &
                              1);
    n->noise.shift = (uint16_t)((n->noise.shift >> 1) | (bit << 14));
    n->noise.count = noise_period[n->noise.period] - 1;
  }
  dmc_clock(n);
  ++n->frame_cycle;
  if (n->frame_cycle == 7457 || n->frame_cycle == 22371)
    quarter(n);
  if (n->frame_cycle == 14913 || n->frame_cycle == (n->frame_mode ? 37281u : 29829u)) {
    quarter(n);
    half(n);
  }
  if (n->frame_cycle >= (n->frame_mode ? 37282u : 29830u)) {
    if (!n->frame_mode && !n->frame_irq_inhibit)
      n->frame_irq = 1;
    n->frame_cycle = 0;
  }
}

static int32_t output(NESState *n) {
  int p = 0, t = 0, no = 0, d = 0, raw;
  unsigned i;
  for (i = 0; i != 2; ++i) {
    NESPulse *q = &n->pulse[i];
    uint16_t target;
    if (!(n->mute_mask & (1u << i)) && q->enabled && q->length &&
        (duty_bits[q->duty] & (1u << q->phase)) &&
        pulse_sweep_target(q, i, &target))
      p += q->constant ? q->volume : q->envelope;
  }
  if (!(n->mute_mask & 4) && n->triangle.enabled && n->triangle.length &&
      n->triangle.linear)
    t = triangle_bits[n->triangle.phase];
  if (!(n->mute_mask & 8) && n->noise.enabled && n->noise.length &&
      !(n->noise.shift & 1))
    no = n->noise.constant ? n->noise.volume : n->noise.envelope;
  /* $4011 is a live DAC. It remains in the TND path after $4015 disables
     DMC playback, exactly as it does on the APU. */
  if (!(n->mute_mask & 16))
    d = n->dmc.output;
  raw = n->pulse_mix[p] + n->tnd_mix[3 * t + 2 * no + d];
  n->dc += (((int64_t)raw << 16) - n->dc) / 4096;
  return raw - (int32_t)(n->dc >> 16);
}

static void reset(void *state) {
  NESState *n = state;
  /* A reset may be called on a fresh caller buffer. Never dereference or
     retain an uninitialised DPCM pointer. Attach ROM again after reset. */
  unsigned i;
  memset(n, 0, sizeof(*n));
  n->noise.shift = 1;
  /* Integer versions of the pulse and TND transfer curves. */
  /* NESdev transfer functions, scaled to signed PCM16 headroom.
     pulse=95.52/(8128/p+100), tnd=163.67/(24329/x+100). */
  for (i = 1; i <= 30; ++i)
    n->pulse_mix[i] = (int16_t)(i * 3129900 / (8128 + 100 * i));
  for (i = 1; i <= 202; ++i)
    n->tnd_mix[i] = (int16_t)(i * 5362800 / (24329 + 100 * i));
}
static void write_reg(void *state, uint16_t a, uint8_t v) {
  NESState *n = state;
  NESPulse *p;
  unsigned i;
  if (a >= 0x4000 && a <= 0x4007) {
    i = (a >> 2) & 1;
    p = &n->pulse[i];
    switch (a & 3) {
    case 0:
      p->duty = v >> 6;
      p->loop = (v >> 5) & 1;
      p->constant = (v >> 4) & 1;
      p->volume = v & 15;
      break;
    case 1:
      p->sweep = v >> 7;
      p->sweep_period = (v >> 4) & 7;
      p->sweep_negate = (v >> 3) & 1;
      p->sweep_shift = v & 7;
      p->sweep_reload = 1;
      break;
    case 2:
      p->timer = (p->timer & 0x700) | v;
      break;
    default:
      p->timer = (p->timer & 255) | ((v & 7) << 8);
      if (p->enabled)
        p->length = length_table[v >> 3];
      p->env_start = 1;
      p->phase = 0;
      break;
    }
    return;
  }
  if (a == 0x4008) {
    n->triangle.linear_control = v >> 7;
    n->triangle.linear_reload = v & 0x7f;
  } else if (a == 0x400a)
    n->triangle.timer = (n->triangle.timer & 0x700) | v;
  else if (a == 0x400b) {
    n->triangle.timer = (n->triangle.timer & 255) | ((v & 7) << 8);
    if (n->triangle.enabled)
      n->triangle.length = length_table[v >> 3];
    n->triangle.linear_reload_flag = 1;
  } else if (a == 0x400c) {
    n->noise.loop = (v >> 5) & 1;
    n->noise.constant = (v >> 4) & 1;
    n->noise.volume = v & 15;
  } else if (a == 0x400e) {
    n->noise.mode = v >> 7;
    n->noise.period = v & 15;
  } else if (a == 0x400f) {
    if (n->noise.enabled)
      n->noise.length = length_table[v >> 3];
    n->noise.env_start = 1;
  } else if (a == 0x4010) {
    n->dmc.control = v;
    n->dmc.irq = 0;
  } else if (a == 0x4011)
    n->dmc.output = v & 0x7f;
  else if (a == 0x4012)
    n->dmc_address = v;
  else if (a == 0x4013)
    n->dmc_length = v;
  else if (a == 0x4015) {
    n->dmc.irq = 0;
    n->pulse[0].enabled = v & 1;
    if (!(v & 1))
      n->pulse[0].length = 0;
    n->pulse[1].enabled = (v >> 1) & 1;
    if (!(v & 2))
      n->pulse[1].length = 0;
    n->triangle.enabled = (v >> 2) & 1;
    if (!(v & 4))
      n->triangle.length = 0;
    n->noise.enabled = (v >> 3) & 1;
    if (!(v & 8))
      n->noise.length = 0;
    n->dmc.enabled = (v >> 4) & 1;
    if (!(v & 16))
      n->dmc.bytes = 0;
    else if (!n->dmc.bytes) {
      dmc_begin(n);
      dmc_fill(n);
    }
  } else if (a == 0x4017) {
    n->frame_mode = (v >> 7) & 1;
    n->frame_irq_inhibit = (v >> 6) & 1;
    if (n->frame_irq_inhibit)
      n->frame_irq = 0;
    n->frame_cycle = 0;
    if (n->frame_mode) {
      quarter(n);
      half(n);
    }
  }
}
static void mute(void *state, uint64_t mask) {
  ((NESState *)state)->mute_mask = mask & 31;
}
static void step(void *state, uint32_t clocks, int32_t *l, int32_t *r) {
  NESState *n = state;
  int64_t sum = 0;
  uint32_t i;
  for (i = 0; i < clocks; ++i) {
    cycle(n);
    sum += output(n);
  }
  if (clocks) {
    *l = *r = (int32_t)(sum / clocks);
  } else {
    int64_t saved = n->dc;
    *l = *r = output(n);
    n->dc = saved;
  }
}
void pm_nes_memory(NESState *n, const uint8_t *d, size_t z) {
  if (n) {
    n->memory = d;
    n->memory_size = z > 32768 ? 32768 : z;
  }
}
uint8_t pm_nes_status(NESState *n) {
  uint8_t r = (n->pulse[0].length ? 1 : 0) | (n->pulse[1].length ? 2 : 0) |
              (n->triangle.length ? 4 : 0) | (n->noise.length ? 8 : 0) |
              (n->dmc.bytes ? 16 : 0) | (n->frame_irq ? 0x40 : 0) |
              (n->dmc.irq ? 0x80 : 0);
  n->frame_irq = 0;
  return r;
}
const PMChipBackend pm_nes_backend = {
    {PM_CHIP_API_VERSION, sizeof(NESState),
     PM_CHIP_CAP_VOICE_MASK | PM_CHIP_CAP_REGISTER_TRACE, "nes-2a03"},
    reset,
    write_reg,
    mute,
    step};
