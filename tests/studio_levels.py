"""Compare integrated loudness and true peaks of the actual Studio loops."""
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from studio.preview import LOOPS


def levels(path):
    result = subprocess.run(
        ["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-af",
         "ebur128=peak=true", "-f", "null", "-"], check=True, capture_output=True)
    summary = result.stderr.decode(errors="replace").rsplit("Summary:", 1)[-1]
    return tuple(float(re.search(label + r":\s+(-?[\d.]+)", summary)[1])
                 for label in ("I", "Peak"))


if __name__ == "__main__":
    readings = {title: levels(file) for title, file, _ in LOOPS}
    target = (readings["Overturn play"][0] + readings["Overturn multi"][0]) / 2
    for title, (loudness, peak) in readings.items():
        print(f"{title:18} {loudness:5.1f} LUFS  {peak:5.1f} dBTP")
        if abs(loudness - target) > 0.6 or peak > -0.5:
            raise SystemExit(f"Check the mix of {title}")
