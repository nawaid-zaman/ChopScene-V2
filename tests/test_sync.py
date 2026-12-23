"""AI upscaling must keep picture and sound together. The upscaler is replaced by a plain copy, the rest is real.
Before the fix every 4 s piece at 29.97 or 23.976 fps came out one part of a frame too long: 60 ms too much after a minute."""
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import WORK

from app import upscale
from app.ffutil import probe, run_ffmpeg

upscale._enlarge_dir = lambda a, b, model, scale: shutil.copytree(a, b)
upscale.installed_models, upscale.program_installed = lambda: ["fast"], lambda: True


def measure(case):
    rate, dur = case
    d = Path(WORK) / rate.replace("/", "_")
    d.mkdir()
    src, out = d / "s.mp4", d / "o.mkv"
    run_ffmpeg(["-f", "lavfi", "-i", f"testsrc2=s=96x54:r={rate}:d={dur + 6}", "-c:v", "libx264", "-preset", "ultrafast", str(src)])
    upscale.upscale_region(src=str(src), info={"width": 96, "height": 54, "fps": probe(src)["fps"]}, start=2.0, end=2.0 + dur,
                           reg={"kind": "full", "w": 96, "h": 54}, scale=2, model="fast", keys=None, out_path=out, workdir=d)
    return rate, dur, (probe(out)["duration"] - dur) * 1000


cases = [("30000/1001", 60.0), ("24000/1001", 61.3), ("30", 20.0), ("25", 21.33), ("60", 20.0)]
bad = 0
with ThreadPoolExecutor(3) as ex:
    for rate, dur, off in ex.map(measure, cases):
        good = abs(off) < 35
        bad += not good
        print(("  PASS  " if good else "  FAIL  ") + f"{rate} fps, {dur} s: less than one frame off  [{off:+.0f} ms]")
print(f"\n{len(cases) - bad} passed, {bad} failed")
sys.exit(1 if bad else 0)
