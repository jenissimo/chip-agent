"""Explicit, auditable PM01 exports to the compact GBM tracker format.

The encoder is vendored in :mod:`pmusic.gbm_core.encoder` from Playdate Juice under
MIT.  This adapter deliberately supports only features it can name in the
export report.  Callers must opt into every approximation with
``allow_lossy=True``.
"""

from __future__ import annotations

from typing import Any

from pmusic.gbm_core.encoder import WAVES, encode_song, encode_stream

from .compiler import CELL
from .score import Score, cell as _cell, decode


_TICK_MILLIHZ = 4_194_304_000 / 70_224
_WAVE_NAMES = ("pulse", "triangle", "saw", "noise")


def _instrument(wave: int, volume: int, target: str, wave_index: int | None,
                losses: list[dict[str, Any]]) -> dict[str, Any]:
    name = f"{_WAVE_NAMES[wave]}-{volume}"
    if target == "playdate":
        osc = {0: "pulse", 1: "triangle", 2: "saw", 3: "noise"}[wave]
        level = round(volume * 15 / 100)
        if level * 100 != volume * 15:
            losses.append(dict(kind="level", wave=_WAVE_NAMES[wave], requested=volume,
                               exported=level, target=target))
        return dict(name=name, kind="pulse" if osc in ("triangle", "saw") else osc,
                    osc=osc, volume=level, envDir=-1, envPace=0,
                    duty=2 if osc == "pulse" else 0, length=0, table=-1, tableSpeed=0,
                    vibSpeed=0, vibDepth=0, vibDelay=0, sweep=0)
    if wave == 0:
        kind, duty, level = "pulse", 2, round(volume * 15 / 100)
    elif wave == 1:
        kind, duty, level = "wave", wave_index or 0, min(range(4), key=lambda i: abs((0, 25, 50, 100)[i] - volume))
    else:
        kind, duty, level = "noise", 0, round(volume * 15 / 100)
    actual = (0, 25, 50, 100)[level] if wave == 1 else level * 100 / 15
    if actual != volume:
        losses.append(dict(kind="level", wave=_WAVE_NAMES[wave], requested=volume,
                           exported=level, target=target))
    return dict(name=name, kind=kind, volume=level, envDir=-1, envPace=0, duty=duty,
                length=0, table=-1, tableSpeed=0, vibSpeed=0, vibDepth=0, vibDelay=0,
                sweep=0)


def _rows(pm: Score, pattern: int, voice: int, target: str, lane_wave: int | None,
          inst_for, losses: list[dict[str, Any]]) -> list[dict[str, Any]]:
    output = []
    for row in range(pm.rows):
        midi, wave, volume, probability = _cell(pm, pattern, voice, row)
        cell: dict[str, Any] = {}
        if midi == 255:
            cell["note"] = -1
        elif midi:
            if target == "dmg" and wave != lane_wave:
                raise ValueError(f"voice {voice} changes hardware waveform in pattern {pattern}, unsupported by dmg")
            note = midi - 24
            maximum = 45 if wave == 3 else 95
            if not 0 <= note <= maximum:
                clipped = min(maximum, max(0, note))
                losses.append(dict(kind="note-range", voice=voice, pattern=pattern,
                                   row=row + 1, midi=midi, exported=clipped + 24))
                note = clipped
            cell["note"] = note
            cell["inst"] = inst_for((wave, volume))
            if probability != 100:
                raise ValueError(f"probabilistic note at voice {voice}, pattern {pattern}, row {row + 1} needs --freeze-seed")
        output.append(cell)
    return output


def _require_allowed(losses: list[dict[str, Any]], allow_lossy: bool) -> None:
    if losses and not allow_lossy:
        first = losses[0]
        raise ValueError(f"PM01 feature {first['kind']} needs --allow-lossy (allow_lossy=True): {first}")


def export(data: bytes, info: dict[str, Any], target: str, *, allow_lossy: bool = False) -> tuple[bytes, dict[str, Any]]:
    """Return a GBM v1/v2 blob and a machine-readable loss/accounting report.

    ``info`` must be from :func:`pmusic.inspect_score.describe`; names are
    used only for diagnostics and never trusted for binary layout.
    """
    if target not in ("dmg", "playdate"):
        raise ValueError("target must be 'dmg' or 'playdate'")
    pm = decode(data)
    if pm.patches:
        raise ValueError("GBM profiles cannot translate PM02 step timing. Use .pmb, render PCM, or supply a plain oscillator arrangement")
    if not isinstance(info, dict) or len(info.get("voices", ())) != pm.voices:
        raise ValueError("info must describe this PM01 score")
    losses: list[dict[str, Any]] = []
    if any(left != right for left, right in pm.orders):
        raise ValueError("variable PM01 order needs an explicit freeze before GBM export")
    exact_ticks = (60 * _TICK_MILLIHZ) / (4 * 1000 * pm.bpm)
    ticks = max(1, round(exact_ticks))
    actual_bpm = 60 * _TICK_MILLIHZ / (4 * 1000 * ticks)
    if actual_bpm != pm.bpm:
        losses.append(dict(kind="tempo", requested_bpm=pm.bpm, exported_bpm=actual_bpm,
                           groove_ticks=ticks))
    signatures: list[tuple[int, int] | None] = []
    voice_waves: list[set[int]] = []
    for voice in range(pm.voices):
        found = None
        waves = set()
        for pattern in range(pm.patterns):
            for row in range(pm.rows):
                note, wave, volume, _probability = _cell(pm, pattern, voice, row)
                if note not in (0, 255):
                    signature = (wave, volume)
                    found = found or signature
                    waves.add(wave)
        signatures.append(found)
        voice_waves.append(waves)
    if target == "playdate":
        used = list(range(pm.voices))
    else:
        used = []
        slots = {0: [], 1: [], 3: []}
        for voice, signature in enumerate(signatures):
            if signature is None:
                continue
            if len(voice_waves[voice]) > 1:
                raise ValueError(f"voice {voice} changes hardware waveform, unsupported by dmg")
            wave, _volume = signature
            target_slots = slots.get(wave)
            if target_slots is None:
                raise ValueError(f"voice {voice} cannot target dmg: saw needs a non-DMG oscillator")
            elif len(target_slots) >= (2 if wave == 0 else 1):
                raise ValueError(f"voice {voice} cannot target dmg: only {2 if wave == 0 else 1} {_WAVE_NAMES[wave]} channels")
            else:
                target_slots.append(voice)
        used = (slots[0] + [None] * (2 - len(slots[0])) +
                [slots[1][0] if slots[1] else None, slots[3][0] if slots[3] else None])
    _require_allowed(losses, allow_lossy)
    version = 2 if target == "playdate" else 1
    output_voices = pm.voices if target == "playdate" else 4
    instruments: list[dict[str, Any]] = []
    inst_by_signature: dict[tuple[int, int], int] = {}

    def inst_for(signature: tuple[int, int] | None) -> int:
        signature = signature or (0, 0)
        if signature not in inst_by_signature:
            wave, volume = signature
            inst_by_signature[signature] = len(instruments)
            instruments.append(_instrument(wave, volume, target, 0 if wave == 1 else None, losses))
        return inst_by_signature[signature]

    converted: list[dict[str, Any]] = []
    converted_index: dict[tuple[tuple[tuple[str, int], ...], ...], int] = {}
    pattern_index: dict[tuple[int, int], int] = {}
    for source_pattern in range(pm.patterns):
        for lane in range(output_voices):
            source_voice = lane if target == "playdate" else used[lane]
            signature = signatures[source_voice] if source_voice is not None else None
            cells = ([{} for _ in range(pm.rows)] if source_voice is None else
                     _rows(pm, source_pattern, source_voice, target,
                           signature[0] if signature else None, inst_for, losses))
            key = tuple(tuple(sorted(cell.items())) for cell in cells)
            pattern_index[source_pattern, lane] = converted_index.setdefault(key, len(converted))
            if pattern_index[source_pattern, lane] == len(converted):
                converted.append(dict(cells=cells))
    music_count = len(converted)
    effect_defs = []
    for effect_index, (name, priority, step_ms, count, raw) in enumerate(pm.effects):
        speed_exact = step_ms * _TICK_MILLIHZ / 1_000_000
        speed = max(1, round(speed_exact))
        actual_ms = speed * 1_000_000 / _TICK_MILLIHZ
        if actual_ms != step_ms:
            losses.append(dict(kind="sfx-speed", sfx=name, requested_ms=step_ms,
                               exported_ms=actual_ms, speed_ticks=speed))
        if priority == 0:
            losses.append(dict(kind="sfx-priority", sfx=name, requested=0, exported=1))
        signature = None
        effect_waves = set()
        rows = []
        for row in range(count):
            note, wave, volume, probability = CELL.unpack_from(raw, row * CELL.size)
            if note not in (0, 255):
                signature = signature or (wave, volume)
                effect_waves.add(wave)
                maximum = 45 if wave == 3 else 95
                gb_note = min(maximum, max(0, note - 24))
                if gb_note != note - 24:
                    losses.append(dict(kind="note-range", sfx=name, row=row + 1, midi=note,
                                       exported=gb_note + 24))
                cell = dict(note=gb_note, inst=inst_for((wave, volume)))
                if probability != 100:
                    raise ValueError(f"probabilistic SFX note {name!r} row {row + 1} requires a fixed attack or sustain for GBM")
            elif note == 255:
                cell = dict(note=-1)
            else:
                cell = {}
            rows.append(cell)
        key = tuple(tuple(sorted(cell.items())) for cell in rows)
        pat = converted_index.setdefault(key, len(converted))
        if pat == len(converted):
            converted.append(dict(cells=rows))
        if target == "dmg":
            if len(effect_waves) > 1:
                raise ValueError(f"SFX {name!r} changes hardware waveform, unsupported by dmg")
            effect_wave = signature[0] if signature else 0
            channel = {0: 0, 1: 2, 3: 3}.get(effect_wave)
            if channel is None:
                raise ValueError(f"SFX {name!r} cannot target dmg: saw needs a non-DMG oscillator")
        else:
            channel = min(effect_index, 7)
        effect_defs.append(dict(name=name, pattern=pat, channel=channel,
                                priority=max(1, priority), speed=speed))
    _require_allowed(losses, allow_lossy)
    orders = [dict(pat=[pattern_index[left, lane] for lane in range(output_voices)], tr=[0] * output_voices)
              for left, _right in pm.orders]
    song: dict[str, Any] = dict(format="gbm-song", version=version, name="ChipAgent export",
                                rows=pm.rows, loop=0, grooves=[[ticks]], instruments=instruments,
                                tables=[], waves=[WAVES["triangle"]()] if target == "dmg" and any(w == 1 for w, _ in inst_by_signature) else [],
                                patterns=converted, orders=orders, sfx=effect_defs)
    if version == 2:
        song.update(voices=output_voices, filter=dict(cutoff=255, resonance=0, mode=1))
    blob = encode_song(song, names=True)
    mapping = [dict(source=index, name=info["voices"][index], wave=None if signature is None else _WAVE_NAMES[signature[0]],
                    output=index if target == "playdate" else used.index(index) if index in used else None)
               for index, signature in enumerate(signatures)]
    # Compare the same music lanes before and after each reduction. Directory,
    # order and SFX bytes stay out of this payload-only measurement.
    streams = [bytes(encode_stream(pattern["cells"])) for pattern in converted[:music_count]]
    lane_ids = [pattern_index[k, v] for k in sorted({a for a, _ in pm.orders})
                for v in range(output_voices)]
    payload = [streams[i] for i in lane_ids]
    # These GBM1/2 exports emit notes and instruments only, no FX payloads.
    skipped = sum(byte - 128 for raw in payload for byte in raw if 128 <= byte < 192)
    rle_bytes = sum(map(len, payload))
    compression = dict(patterns_saved=pm.patterns * output_voices - music_count,
                       music_cell_bytes=len(lane_ids)*pm.rows*4,
                       stream_before_rle=rle_bytes + skipped, stream_after_rle=rle_bytes,
                       shared_stream_bytes=sum(map(len, set(payload))))
    report = dict(target=target, gbm_version=version, source_bytes=len(data), output_bytes=len(blob),
                  rows=pm.rows, source_voices=pm.voices, output_voices=output_voices,
                  source_patterns=pm.patterns, output_patterns=len(converted), mapping=mapping,
                  instruments=len(instruments), sfx=[item["name"] for item in effect_defs],
                  losses=losses, allowed_lossy=allow_lossy,
                  semantics=dict(note_mapping="GBM note = MIDI - 24 (C1 is 0)",
                                 noise_mapping="noise receives the same mapped note; 0..45 only"),
                  compression=compression)
    return blob, report
