"""Draws the small pictures of the preset designs for the design picker (web/designs/*.webp).

    python tools/make_design_pictures.py                 all of them
    python tools/make_design_pictures.py wavecut         only these

The speaker is drawn, so no real person is shown. The design itself comes from the real render pipeline."""
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
work = Path(tempfile.mkdtemp(prefix="chopscene_pictures_"))
os.environ.setdefault("CHOPSCENE_DATA", str(work / "data"))

import cv2  # noqa: E402
import numpy as np  # noqa: E402

from app import render  # noqa: E402

AT = {"wordpile": 2.6, "typestack": 2.6, "quietluxe": 2.6, "monoserif": 2.6, "redword": 2.6, "spreadwords": 2.6, "stickerpop": 2.6, "tinytype": 2.6, "curvedwords": 2.6, "liquidchrome": 2.6, "glitchcut": 2.6, "blackoutword": 1.65,
      "emojibeat": 1.2, "chalkoutline": 2.6, "holographic": 2.6, "infront": 2.6, "behindspeaker": 2.6, "popcutout": 1.75, "neonoutline": 1.9, "ghostwords": 2.6, "freezepaint": 2.6}                      # the moment to show, when 1.5 seconds into the clip is not the best one
SAID = [("Your", .1), ("words", .5), ("light", .9), ("up", 1.2), ("right", 1.45), ("here", 2.0)]


def speaker() -> Path:
    """Four seconds of a drawn person in front of a soft background."""
    w, h = 1920, 1080
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    k = ((x - 660) / 600 * .5 + y / h * .5).clip(0, 1)[..., None]
    pic = np.array([120, 74, 50], np.float32) * (1 - k) + np.array([128, 62, 108], np.float32) * k            # blue to plum (BGR)
    big, all_of_it = np.zeros((h * 2, w * 2), np.uint8), np.zeros((h, w), np.float32)

    def add(draw, color, soft=1.2):
        big[:] = 0
        draw(big)
        m = cv2.GaussianBlur(cv2.resize(big, (w, h), interpolation=cv2.INTER_AREA), (0, 0), soft).astype(np.float32)[..., None] / 255
        nonlocal pic, all_of_it
        all_of_it = np.maximum(all_of_it, m[..., 0])
        pic = pic * (1 - m) + np.array(color, np.float32) * m
    c = w                                                                                                     # the middle, at double size
    body, head = (176, 128, 104), (214, 172, 150)
    add(lambda b: cv2.ellipse(b, (c, 2180), (700, 1010), 0, 0, 360, 255, -1), body)                              # shoulders
    add(lambda b: cv2.rectangle(b, (c - 92, 860), (c + 92, 1200), 255, -1), body, 3)                          # neck
    add(lambda b: cv2.ellipse(b, (c, 730), (222, 280), 0, 0, 360, 255, -1), head)                             # head
    cv2.imwrite(str(work / "shape.png"), (all_of_it * 255).astype(np.uint8))
    out = work / "speaker.mp4"
    v = cv2.VideoWriter(str(out), cv2.VideoWriter_fourcc(*"mp4v"), 30, (w, h))
    frame = pic.clip(0, 255).astype(np.uint8)
    for _ in range(120):
        v.write(frame)
    v.release()
    return out


def known_shape(inputs, crop, dur, out, *, w, h, **_) -> dict:
    """The mask for the designs that cut the speaker out. The model looks for real people; here the shape is known."""
    head = crop.partition(",scale=")[0]
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-r", "30", "-t", f"{dur}", "-i", str(work / "shape.png"), "-vf", f"{head},scale={w}:{h}:flags=area,format=gray", "-c:v", "ffv1", str(out)], check=True)
    return {"path": str(out), "light": 110.0, "heads": [225 / 1080] * 120}                     # where the drawn head begins


def main() -> None:
    render.cutout.make = known_shape
    wanted = sys.argv[1:] or [p["id"] for p in render.presets.PRESETS]
    src = str(speaker())
    words = [{"w": t, "s": s, "e": s + .3} for t, s in SAID]
    folder = ROOT / "web" / "designs"
    folder.mkdir(exist_ok=True)
    for fmt in wanted:
        still = work / f"{fmt}.jpg"
        render.render_preview(src=src, info={"width": 1920, "height": 1080, "has_audio": False}, start=0, end=4, title="Your title goes here",
                              words=words, fmt=fmt, captions=True, show_title=True, out_path=still, workdir=work, name=fmt, at=AT.get(fmt, 1.75 if fmt != "letterwindow" else .9))
        cv2.imwrite(str(folder / f"{fmt}.webp"), cv2.resize(cv2.imread(str(still)), (270, 480), interpolation=cv2.INTER_AREA), [cv2.IMWRITE_WEBP_QUALITY, 82])
        print(fmt, (folder / f"{fmt}.webp").stat().st_size // 1024, "KB")


if __name__ == "__main__":
    main()
