"""Draws the backgrounds of the framed preset designs: still pictures into frames/ and four gentle moving ones into loops/.

    python tools/make_design_frames.py            all of them
    python tools/make_design_frames.py bento      only some

Everything is computed here; there is no footage and no bought picture in it. The video itself, the title and the captions
are laid over these pictures by app/presets_framed.py, which must use the same positions."""
from __future__ import annotations

import math
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
W, H = 1080, 1920
Y, X = np.mgrid[0:H, 0:W].astype(np.float32)
RND = np.random.default_rng(5)


def rgb(c: str) -> np.ndarray:
    return np.array([int(c[i:i + 2], 16) for i in (1, 3, 5)], np.float32)


def flat(c: str) -> np.ndarray:
    return np.ones((H, W, 3), np.float32) * rgb(c)


def box(x: float, y: float, w: float, h: float, top: float = 0, bottom: float | None = None, turn: float = 0) -> np.ndarray:
    """How much of every pixel a box with round corners covers (0 to 1). `turn` = degrees, around its middle."""
    bottom = top if bottom is None else bottom
    cx, cy = x + w / 2, y + h / 2
    dx, dy = X + 0.5 - cx, Y + 0.5 - cy
    if turn:
        c, s = math.cos(math.radians(turn)), math.sin(math.radians(turn))
        dx, dy = dx * c + dy * s, dy * c - dx * s
    rad = np.where(dy < 0, top, bottom)
    qx, qy = np.abs(dx) - (w / 2 - rad), np.abs(dy) - (h / 2 - rad)
    d = np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - rad
    return np.clip(0.5 - d, 0, 1)


def disc(x: float, y: float, rad: float) -> np.ndarray:
    return np.clip(rad + 0.5 - np.hypot(X + 0.5 - x, Y + 0.5 - y), 0, 1)


def lay(im: np.ndarray, mask: np.ndarray, c, alpha: float = 1.0) -> np.ndarray:
    c = rgb(c) if isinstance(c, str) else c
    a = (mask * alpha)[..., None]
    return im * (1 - a) + c * a


def shadow(im: np.ndarray, mask: np.ndarray, dy: int, blur: float, c: str, alpha: float) -> np.ndarray:
    return lay(im, cv2.GaussianBlur(np.roll(mask, dy, 0), (0, 0), blur), c, alpha)


def ramp(d: np.ndarray, *stops) -> np.ndarray:
    """Colours along a distance: (position, colour), ..."""
    out = np.zeros((*d.shape, 3), np.float32)
    ps = [p for p, _ in stops]
    for k in range(3):
        out[..., k] = np.interp(d, ps, [rgb(c)[k] for _, c in stops])
    return out


def paper(im: np.ndarray, much: float) -> np.ndarray:
    """A little unevenness, like paper."""
    n = cv2.GaussianBlur(RND.normal(0, 1, (H, W)).astype(np.float32), (0, 0), 0.9) * 2.2
    big = cv2.resize(RND.normal(0, 1, (H // 60, W // 60)).astype(np.float32), (W, H), interpolation=cv2.INTER_CUBIC)
    return im + (n * much + big * much * 0.6)[..., None]


def torn(mask: np.ndarray, rough: float, seed: int) -> np.ndarray:
    """The same shape with a torn edge."""
    g = np.random.default_rng(seed)
    move = []
    for _ in range(2):
        m = np.zeros((H, W), np.float32)
        for step, k in ((90, 1.0), (40, 0.6), (18, 0.4), (8, 0.25), (4, 0.14)):
            m += cv2.resize(g.normal(0, 1, (H // step + 2, W // step + 2)).astype(np.float32), (W, H), interpolation=cv2.INTER_CUBIC) * rough * k * 0.5
        move.append(m)
    return cv2.remap(mask, X + move[0], Y + move[1], cv2.INTER_LINEAR)


def film():
    return paper(flat("#0b0907"), 0.4)


def midnightgold():
    im = ramp(np.hypot((X - 540) / 1.0, Y - 806) / 1240, (0, "#15264a"), (0.72, "#070d1d"))
    gold = "#c9a45c"
    im = lay(im, box(90, 478, 900, 900) - box(92, 480, 896, 896), gold)
    return lay(im, box(109, 497, 862, 862), gold, 0.6)


def titanium():
    d = np.hypot((X - 540) / 972, (Y - 154) / 768)
    im = ramp(d, (0, "#3a3d45"), (0.6, "#121317"), (1, "#08080a"))
    v = box(60, 430, 960, 960, 40)
    im = shadow(im, v, 50, 50, "#000000", 0.8)
    return lay(im, box(58, 428, 964, 964, 42), "#ffffff", 0.2)


def voicering():
    return ramp(np.hypot(X - 540, Y - 864) / 1200, (0, "#2b1c57"), (0.62, "#110a26"))


def papereditorial():
    return paper(flat("#efe7d8"), 1.3)


def frontpage():
    im = flat("#e4e0d6")
    for y, h in ((160, 6), (170, 2), (540, 2), (1500, 2), (1506, 6)):
        im = lay(im, box(70, y, 940, h), "#141414")
    return paper(im, 1.5)


def instantphoto():
    im = paper(ramp((X * 0.5 + Y * 0.87) / 2210, (0, "#d9c8b4"), (1, "#bfa88f")), 1.6)
    card = box(110, 370, 860, 1090, turn=-2.6)
    im = shadow(im, card, 34, 30, "#3c2610", 0.45)
    im = shadow(im, card, 3, 4, "#3c2610", 0.3)
    im = lay(im, card, "#fdfbf6")
    tape = box(400, 322, 280, 84, turn=1.6)
    return lay(shadow(im, tape, 3, 4, "#000000", 0.14), tape, "#f4e2a0", 0.72)


def nordiccalm():
    return lay(flat("#f4f5f0"), box(0, 760, W, 1160), "#cfd9cb")


def bento():
    return flat("#e9e9ee")


def torncollage():
    im = paper(flat("#2f5bd8"), 1.2)
    im = lay(im, torn(box(-60, 900, 1240, 420, turn=-7), 9, 3), "#ffcf33")
    sheet = torn(box(88, 458, 904, 880, turn=1.8), 7, 4)
    return paper(lay(shadow(im, sheet, 20, 20, "#000000", 0.4), sheet, "#ffffff"), 0.4)


def posterdot():
    return paper(lay(flat("#f2efe6"), disc(680, 980, 480), "#ff4a1c"), 0.8)


def neobrutal():
    im = lay(flat("#ffd60a"), box(80, 490, 900, 800), "#000000")
    return lay(lay(im, box(64, 474, 900, 800), "#000000"), box(72, 482, 884, 784), "#ffffff")


def seventiessun():
    im = flat("#f3d9a4")
    for c, r in (("#5b2314", 800), ("#c9502a", 655), ("#e27a33", 590), ("#f0ab4c", 525), ("#f3d9a4", 460)):
        im = lay(im, np.maximum(disc(540, 900, r), box(540 - r, 900, 2 * r, 1100)), c)
    return paper(lay(im, box(0, 0, W, 395), "#a83a1b"), 1.4)


def tape(color: str, turn: float):
    """A tape across the screen with its shadow, on a see-through background (the rows 1116 to 1596)."""
    m = box(540 - 900, 1356 - 58, 1800, 116, turn=turn)
    dark = cv2.GaussianBlur(np.roll(m, 16, 0), (0, 0), 13) * 0.52
    a = m + dark * (1 - m)
    return np.dstack([lay(flat("#000000"), m / np.maximum(a, 1e-4), color), a * 255])[1116:1596]


def window(im: np.ndarray, x: int, y: int, w: int, h: int) -> np.ndarray:
    """An old computer window with an empty title bar."""
    im = lay(im, box(x - 3, y - 3, w + 6, h + 6), "#000000")
    im = lay(lay(im, box(x, y, w, h), "#222222"), box(x, y, w - 4, h - 4), "#ffffff")
    im = lay(im, box(x + 4, y + 4, w - 8, h - 8), "#c3c3c3")
    bar = box(x + 10, y + 10, w - 20, 62)
    im = im * (1 - bar[..., None]) + ramp((X - x) / w, (0, "#000a80"), (1, "#1d85d3")) * bar[..., None]
    bx, by = x + w - 64, y + 18
    im = lay(lay(im, box(bx, by, 46, 46), "#444444"), box(bx, by, 43, 43), "#ffffff")
    im = lay(im, box(bx + 3, by + 3, 40, 40), "#c3c3c3")
    pen = np.zeros((H, W), np.uint8)
    for a, b in (((12, 12), (33, 33)), ((33, 12), (12, 33))):
        cv2.line(pen, (bx + a[0], by + a[1]), (bx + b[0], by + b[1]), 255, 5, cv2.LINE_AA)
    return lay(im, pen / 255, "#000000")


def retrodesktop():
    return window(flat("#0a8583"), 60, 190, 900, 900)


def retronote():
    """The second window, which only comes with captions."""
    im = window(flat("#0a8583"), 130, 1130, 890, 380)
    return lay(lay(im, box(140, 1208, 870, 292), "#555555"), box(143, 1211, 867, 289), "#ffffff")[1120:1520, 120:1030]


def neonnight():
    im = ramp(np.hypot(X - 540, Y - 960) / 1101, (0, "#25104a"), (0.7, "#07030f"))
    tube = box(96, 500, 888, 870, 60) - box(103, 507, 874, 856, 53)
    for blur, alpha, c in ((58, 9, "#ff00c8"), (22, 3.4, "#ff00c8"), (8, 1.5, "#ff3df0")):
        im = lay(im, np.clip(cv2.GaussianBlur(tube, (0, 0), blur) * alpha, 0, 0.9), c)
    return lay(im, tube, "#fff0fd")


# --- moving ones: every movement comes back to where it began ---------------------------------------------------------------
def blobs(shape, spots, base: str, turn: float):
    """Soft spots of colour that drift in small circles."""
    h, w = shape
    y, x = np.mgrid[0:h, 0:w].astype(np.float32)
    im = np.ones((h, w, 3), np.float32) * rgb(base)
    for cx, cy, dx, dy, q, c, size in spots:
        d = np.hypot(x - w * (cx + dx * math.sin(turn + q)) / 100, y - h * (cy + dy * math.cos(turn + q)) / 100) / (np.hypot(w, h) * size)
        a = np.clip(1 - d, 0, 1)[..., None]
        im = im * (1 - a) + rgb(c) * a
    return im, x, y


def holographic(k: float):
    im, x, y = blobs((960, 540), [(40, 98, 16, 12, 4, "#a8ffe3", .55), (85, 72, 16, 12, 3, "#ffe9b0", .5), (25, 62, 16, 12, 2, "#c6b8ff", .55), (88, 22, 16, 12, 1, "#b8f3ff", .52), (12, 12, 16, 12, 0, "#ffd6f5", .5)], "#e9e2ff", k * 2 * math.pi)
    p = ((x * 0.883 + y * 0.469) / 85 - 3 * k) % 1
    return im + (255 - im) * (0.42 * np.clip(1 - np.abs(p - 0.5) / 0.4, 0, 1) ** 1.6)[..., None]


def peachhaze(k: float):
    return blobs((960, 540), [(85, 75, 12, 9, 4, "#f7a6c8", .55), (10, 45, 12, 9, 2, "#ffb3a0", .55), (80, 10, 12, 9, 0, "#ffe3b8", .5)], "#ffd2bd", k * 2 * math.pi)[0]


def voltage(k: float):
    y, x = np.mgrid[0:960, 0:540].astype(np.float32)
    a = 0.5 + 0.28 * math.sin(2 * math.pi * 3 * k) + 0.2 * math.sin(2 * math.pi * 7 * k + 1)
    d = np.hypot((x - 270) / (540 * (0.85 + 0.22 * a)), (y - 960) / (960 * (0.26 + 0.2 * a)))
    im = ramp(d, (0, "#d4ff3a"), (0.32, "#23e06b"), (0.62, "#07552f"), (0.9, "#030604"))
    d = np.hypot((x - 459) / 324, y / (960 * (0.16 + 0.08 * a)))
    return np.maximum(im, ramp(d, (0, "#0c6b3c"), (0.85, "#030604")))


def haloedge(k: float):
    """The glowing ring around the video, 1080 x 1080."""
    y, x = np.mgrid[0:1080, 0:1080].astype(np.float32)
    turn = ((np.degrees(np.arctan2(x - 540, 540 - y)) - 210 - 360 * k) % 360) / 360
    im = ramp(turn, *[(i / 6, c) for i, c in enumerate(("#ff7a3d", "#ff3d8b", "#a24bff", "#3d8bff", "#3de0ff", "#ffd23d", "#ff7a3d"))])
    ring = box(84, 84, 912, 912, 72)[:1080]
    glow = cv2.GaussianBlur(ring, (0, 0), 48) * (0.62 + 0.14 * math.sin(2 * math.pi * 2 * k))
    a = np.maximum(ring, glow)[..., None]
    return rgb("#050507") * (1 - a) + im * a


# --- behind the speaker who is cut out (app/presets_cutout.py) ---------------
def smooth(a: float, b: float, v):
    v = np.clip((v - a) / (b - a), 0, 1)
    return v * v * (3 - 2 * v)


def ghostwords():
    d = np.hypot((X - W / 2) / (0.85 * W), (Y - 0.36 * H) / (0.55 * H))
    return ramp(d, (0, "#ffd99a"), (0.55, "#d98a3d"), (1, "#6e3410"))


def waves(k: float):
    """Fifteen sheets of paper with a wavy edge, each one with a shadow on the sheet behind it."""
    im = (rgb("#ffb88c") + (rgb("#fce6c7") - rgb("#ffb88c")) * (1 - Y / H)[..., None]).astype(np.float32)
    x, t = np.arange(W, dtype=np.float32), 2 * math.pi * k
    for i in range(15):
        edge = H - 1780 + i * 122 - 46 * np.sin(x * .0045 + i * 1.15 + t) - 26 * np.sin(x * .0105 - i * .8 - t * (1 + i % 2))
        q = i / 14
        c = rgb("#fc9e80") + (rgb("#8c3d9e") - rgb("#fc9e80")) * smooth(0, .5, q)
        c = c + (rgb("#171f5c") - c) * smooth(.45, 1, q)
        a, z = max(0, int(edge.min()) - 170), min(H, int(edge.max()) + 200)
        d = np.arange(a, z, dtype=np.float32)[:, None] - edge
        im[a:z] *= (1 - .42 * np.exp(np.minimum(d, 0) / 34) * (d < 0))[..., None]
        on = smooth(-1, 1, d)[..., None]
        im[a:z] = im[a:z] * (1 - on) + c * (1 + .16 * np.exp(-np.maximum(d, 0) / 14))[..., None] * on
        im[z:] = c
    return im


def popdots(k: float):
    """Red dots on orange that move by one row and column in the time of the loop. The design turns the colour."""
    im = ramp(Y / H, (0, "#ff7a2f"), (1, "#ffb02f"))
    u, v = (X - 34 * k) % 34 - 17, (Y - 34 * k) % 34 - 17
    im = lay(im, np.clip(8.6 - np.hypot(u, v), 0, 1), "#ff2d6f")
    return lay(im, 1 - smooth(.2, .62, np.hypot((X - W / 2) / (0.9 * W), (Y - .42 * H) / (0.58 * H))), "#ffb02f")


_ROUGH = None


def strokes(k: float):
    """Four rough brush strokes that run across a dark wall, one after the other. Not a loop: the last picture stays."""
    global _ROUGH
    if _ROUGH is None:
        r = np.random.default_rng(3)

        def noise(nx: int, ny: int):
            return cv2.resize(r.uniform(-1, 1, (ny, nx)).astype(np.float32), (W, H), interpolation=cv2.INTER_CUBIC)
        _ROUGH = sum(noise(7 * 2 ** i, 96 * 2 ** min(i, 2)) * a for i, a in enumerate((1, .6, .4, .25)))
    im, t = flat("#121212"), k * 18 / 17 * 0.6
    for i, (c, a, b) in enumerate((("#1ee3a2", 420, 250), ("#17c7ff", 720, 560), ("#7a4bff", 1020, 880), ("#ff3d8f", 1330, 1190))):
        gone = 1 - (1 - min(1.0, max(0.0, (t - i * .075) / .35))) ** 3
        if gone <= 0:
            continue
        a, b = (a, b) if i % 2 == 0 else (b, a)
        far = np.abs(Y - (a + (b - a) * X / W) + _ROUGH * 34) - 122
        run = (X if i % 2 == 0 else W - X) + _ROUGH * 60 - gone * (W + 260) + 130
        im = lay(im, np.clip(-far / 1.5, 0, 1) * np.clip(-run / 2, 0, 1), rgb(c) * (1 + .05 * np.clip(_ROUGH, -1, 1))[..., None])
    return im


STILL = {f.__name__: f for f in (film, midnightgold, titanium, voicering, papereditorial, frontpage, instantphoto, nordiccalm, bento, torncollage, posterdot, neobrutal, seventiessun, retrodesktop, retronote, neonnight)}
STILL["ghostwords"] = ghostwords
STILL |= {"tapewhite": lambda: tape("#f4f4ef", 9), "tapeyellow": lambda: tape("#ffe11a", -7)}
MOVING = {"holographic": (holographic, 360, 27), "peachhaze": (peachhaze, 360, 26), "voltage": (voltage, 360, 26), "haloedge": (haloedge, 154, 26),
          "waves": (waves, 300, 25), "popdots": (popdots, 34, 22), "strokes": (strokes, 18, 20)}


def main() -> None:
    for name in sys.argv[1:] or [*STILL, *MOVING]:
        if name in STILL:
            (ROOT / "frames").mkdir(exist_ok=True)
            out = ROOT / "frames" / f"{name}.webp"
            im = np.clip(STILL[name](), 0, 255).round().astype(np.uint8)
            im = im[..., [2, 1, 0, 3] if im.shape[2] == 4 else [2, 1, 0]]
            cv2.imencode(".webp", im, [cv2.IMWRITE_WEBP_QUALITY, 88])[1].tofile(str(out))
        else:
            draw, n, crf = MOVING[name]
            out = ROOT / "loops" / f"{name}.mp4"
            h, w = draw(0).shape[:2]
            p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "bgr24", "-s", f"{w}x{h}", "-r", "30", "-i", "-", "-c:v", "libx264", "-preset", "slow",
                                  "-crf", str(crf), "-vf", "scale=out_color_matrix=bt709", "-colorspace", "bt709", "-pix_fmt", "yuv420p", "-g", "60", "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
            dots = np.random.default_rng(1).uniform(-0.8, 0.8, (h, w, 1)).astype(np.float32)          # against visible steps in soft colours
            for i in range(n):
                p.stdin.write(np.clip(draw(i / n) + dots, 0, 255).round().astype(np.uint8)[..., ::-1].tobytes())
            p.stdin.close()
            p.wait()
        print(name, out.stat().st_size // 1024, "KB", flush=True)


if __name__ == "__main__":
    main()
