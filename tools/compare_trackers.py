"""Compare the two speaker-following engines (YuNet and MediaPipe) on a stretch of any video.

    ChopSceneEnv\\Scripts\\python.exe tools\\compare_trackers.py "path\\to\\video.mp4" --start 300 --end 360

It prints a table (speed, how often a face was found, camera cuts, how many times the window moves, how often the two
engines put the window in the same place) and writes a picture next to the video, `<video>_compare.jpg`.
In the picture every row is one engine and every column one moment. White boxes are faces, the amber box is the face
being followed, and the green frame is the portrait window the clip would be cut with. Look at the moments right after
a camera cut and at the moments where two people are on screen: that is where the engines differ.
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config, tracking  # noqa: E402
from app.ffutil import probe  # noqa: E402

TILE_W, TILE_H = 480, 270


def frame_at(src: str, t: float) -> np.ndarray:
    raw = subprocess.run([config.find_binary("ffmpeg"), "-v", "error", "-ss", f"{t:.3f}", "-i", src, "-frames:v", "1",
                          "-vf", f"scale={TILE_W}:{TILE_H}", "-f", "rawvideo", "-pix_fmt", "bgr24", "-"],
                         capture_output=True).stdout
    if len(raw) != TILE_W * TILE_H * 3:
        return np.zeros((TILE_H, TILE_W, 3), np.uint8)
    return np.frombuffer(raw, np.uint8).reshape(TILE_H, TILE_W, 3).copy()


def tile(src: str, res: dict, t: float, label: str) -> np.ndarray:
    import cv2
    fr = frame_at(src, t)
    if not res["samples"]:
        return fr
    sample = min(res["samples"], key=lambda s: abs(s[0] - t))
    for x, y, w, h, _tid, act, pick in sample[2]:
        colour = (0, 170, 255) if pick else (255, 255, 255)
        cv2.rectangle(fr, (int(x * TILE_W), int(y * TILE_H)), (int((x + w) * TILE_W), int((y + h) * TILE_H)), colour, 2)
    cw = res["crop_frac"]
    c = tracking.window_center(res["keys"], t, cw)
    x0, x1 = int((c - cw / 2) * TILE_W), int((c + cw / 2) * TILE_W)
    fr[:, :max(0, x0)] = (fr[:, :max(0, x0)] * 0.35).astype(np.uint8)
    fr[:, max(0, x1):] = (fr[:, max(0, x1):] * 0.35).astype(np.uint8)
    cv2.rectangle(fr, (x0, 0), (x1, TILE_H - 1), (0, 200, 0), 2)
    cv2.putText(fr, f"{label}  t={t:.1f}", (6, 18), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 255), 1)
    return fr


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("video")
    ap.add_argument("--start", type=float, default=0.0, help="where to start, in seconds")
    ap.add_argument("--end", type=float, default=60.0, help="where to stop, in seconds")
    ap.add_argument("--moments", type=int, default=8, help="how many moments to put in the picture")
    args = ap.parse_args()

    import cv2
    src = args.video
    info = probe(src)
    end = min(args.end, info["duration"])
    results = {}
    for eng in tracking.ENGINES:
        why = tracking.available(eng)
        if why:
            print(f"{eng}: skipped - {why}")
            continue
        results[eng] = tracking.analyse(src, info, args.start, end, eng, keep_samples=True)

    if not results:
        sys.exit("No face detector is available.")
    minutes = (end - args.start) / 60
    print(f"\n{Path(src).name}  {args.start:.0f}s to {end:.0f}s  ({minutes:.1f} min of video)\n")
    head = f"{'engine':<11}{'time':>8}{'s/min':>8}{'face found':>12}{'cuts':>6}{'window moves':>14}{'speaker switches':>18}{'ms/frame':>10}"
    print(head + "\n" + "-" * len(head))
    for eng, r in results.items():
        st = r["stats"]
        found = 100 * st["frames_with_face"] / max(1, st["frames"])
        print(f"{eng:<11}{r['seconds']:>7.1f}s{r['seconds'] / max(minutes, 0.01):>8.1f}{found:>11.0f}%{st['cuts']:>6}"
              f"{max(0, st['keys'] - st['shots']):>14}{st['speaker_switches']:>18}{st['detect_ms_per_frame']:>10}")

    names = list(results)
    if len(names) == 2:
        a, b = results[names[0]], results[names[1]]
        ts = np.arange(args.start + 0.5, end - 0.5, 0.25)
        cw = a["crop_frac"]
        same = [abs(tracking.window_center(a["keys"], t, cw) - tracking.window_center(b["keys"], t, cw)) < 0.04 for t in ts]
        print(f"\nThe two engines put the window in the same place {100 * np.mean(same):.0f}% of the time.")

    cuts = sorted({c for r in results.values() for c in r["cuts"]})
    moments = list(np.linspace(args.start + 1, end - 1, args.moments))
    moments = sorted(set([round(m, 1) for m in moments] + [round(c + 0.4, 1) for c in cuts[:4]]))[: max(args.moments, 8) + 4]
    rows = []
    for eng, r in results.items():
        tiles = [tile(src, r, t, eng) for t in moments]
        while len(tiles) % 4:
            tiles.append(np.zeros_like(tiles[0]))
        rows.append(np.vstack([np.hstack(tiles[i:i + 4]) for i in range(0, len(tiles), 4)]))
    sheet = np.vstack(rows)
    out = Path(src).with_name(Path(src).stem + "_compare.jpg")
    cv2.imwrite(str(out), sheet)
    print(f"\nPicture written to {out}")


if __name__ == "__main__":
    main()
