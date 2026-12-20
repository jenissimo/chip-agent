"""Streaming measurements for signed-16-bit stereo PCM.

The values here are simple sample measurements.  They deliberately do not
claim to be loudness units, true peak, or a psychoacoustic analysis.
"""

from __future__ import annotations

from collections.abc import Iterable
from math import log10, sqrt
from struct import Struct


_FRAME = Struct("<hh")
_SCALE = 32768.0


def analyze(chunks: Iterable[bytes | bytearray | memoryview], rate: int) -> dict:
    """Return bounded-memory measurements for an iterable of stereo PCM blocks.

    ``chunks`` is consumed exactly once.  Every block must contain complete
    interleaved stereo frames, including empty blocks.  ``rate`` is validated
    because callers pass it alongside audio, although these sample metrics do
    not currently depend on its value.
    """
    if isinstance(rate, bool) or not isinstance(rate, int) or rate <= 0:
        raise ValueError("rate must be a positive integer")

    frames = silent_frames = clipped_frames = 0
    left_sum = right_sum = 0
    square_sum = 0
    peak = 0
    peak_frame: int | None = None

    for chunk in chunks:
        data = memoryview(chunk).cast("B")
        if data.nbytes % _FRAME.size:
            raise ValueError("PCM chunk ends with an incomplete stereo frame")
        for left, right in _FRAME.iter_unpack(data):
            magnitude = max(abs(left), abs(right))
            if magnitude > peak:
                peak = magnitude
                peak_frame = frames
            if left == 0 and right == 0:
                silent_frames += 1
            if left in (-32768, 32767) or right in (-32768, 32767):
                clipped_frames += 1
            left_sum += left
            right_sum += right
            square_sum += left * left + right * right
            frames += 1

    count = max(frames, 1)
    peak_dbfs = None if peak == 0 else 20.0 * log10(peak / _SCALE)
    rms = sqrt(square_sum / (count * 2))
    return {
        "frames": frames,
        "peak_dbfs": peak_dbfs,
        "rms_dbfs": None if rms == 0 else 20.0 * log10(rms / _SCALE),
        "dc": (left_sum / (count * _SCALE), right_sum / (count * _SCALE)),
        "clipped_frames": clipped_frames,
        "peak_frame": peak_frame,
        "silent_frames": silent_frames,
    }
