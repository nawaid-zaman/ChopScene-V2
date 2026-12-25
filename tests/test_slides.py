"""Parts of a clip without a speaker (a slide, a photo): the whole picture is shown, then the speaker is followed again.
Uses a drawn slide between two pieces of the test video, on an isolated server (stand-in AI, real ffmpeg and face detectors)."""
import json, os, subprocess, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import requests

from common import B, DATA, PATIENCE, VIDEO, WORK
from app import config, render, tracking
from app.ffutil import probe

FF = config.find_binary("ffmpeg")
PASS, FAIL = [], []


def ok(name, cond, extra=""):
    (PASS if cond else FAIL).append(name)
    print(("  PASS  " if cond else "  FAIL  ") + name + (f"  [{extra}]" if extra else ""), flush=True)


def ff(*a, cwd=None): subprocess.run([FF, "-y", "-v", "error", *map(str, a)], check=True, cwd=cwd)


def frame(path, t, w=270, h=480):
    raw = subprocess.run([FF, "-v", "error", *(["-ss", f"{t:.3f}"] if t else []), "-i", str(path), "-frames:v", "1", "-vf", f"scale={w}:{h}", "-f", "rawvideo",
                          "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(h, w, 3).astype(np.float32)


# ------------------------------------------------------------------ 1. the rules, without any video
print("\n1) which parts count as nobody there")
A, Z = np.random.default_rng(1).random((18, 32)).astype(np.float32) * 255, np.random.default_rng(2).random((18, 32)).astype(np.float32) * 255


def shot(t0, text, face=A, empty=Z):
    """'#' a face, '.' nobody, one sign per sample (8 a second)."""
    return [{"t": t0 + i / 8, "faces": [{"id": 1, "box": (0, 0, 9, 9), "act": 0}] if c == "#" else [], "tiny": face if c == "#" else empty} for i, c in enumerate(text)]


def parts(*shots):
    out, b, t = [], [], 0.0
    for text, *kw in shots:
        out.append(shot(t, text, **(kw[0] if kw else {})))
        b.append((t, t + len(text) / 8))
        t += len(text) / 8
    return [(p["a"], p["b"], p["ga"], p["gb"]) for p in tracking.find_whole(out, b)]


S = "#" * 40
ok("a slide between two cuts is shown whole, exactly between them", parts((S,), ("." * 24,), (S,)) == [(5, 8, 0, 0)])
ok("a flash shorter than a second is left alone", parts((S,), ("." * 6,), (S,)) == [])
ok("several short pictures in a row count together", parts((S,), ("." * 6,), ("." * 6,), (S,)) == [(5, 6.5, 0, 0)])
ok("a wrong face find on a slide does not matter", parts((S,), ("." * 20 + "#" + "." * 9,), (S,)) == [(5, 8.75, 0, 0)])
ok("a slide that fades in is found, with a soft change", parts(("#" * 24 + "." * 24 + "#" * 24,)) == [(3, 6, .4, .4)])
ok("a short gap inside a shot is left alone", parts(("#" * 24 + "." * 16 + "#" * 24,)) == [])
ok("a speaker who turns away for long keeps the window", parts(("#" * 24 + "." * 32 + "#" * 24, {"empty": A})) == [])
ok("nobody in the whole clip: the whole picture all the time", parts(("." * 80,)) == [(0, 10, 0, 0)])


def sized(width, small):
    sh = [{"t": i / 8, "faces": [{"id": 1, "box": (0, 0, width, width), "act": 0}], "tiny": A} for i in range(40)]
    return len(tracking.find_whole([sh], [(0, 5)], small))


ok("tiny people in an animation do not count as a speaker", sized(18, 30) == 1 and sized(45, 30) == 0)
ok("a speaker all the time: nothing changes", parts((S,), (S,)) == [])

print("\n2) keys, window and moments")
keys = tracking.add_whole([{"t": 0, "x": .3, "g": 0}, {"t": 6, "x": .5, "g": 0}, {"t": 8, "x": .8, "g": 0}, {"t": 12, "x": .4, "g": .5}],
                          [{"a": 5, "b": 8, "ga": 0, "gb": 0}], 20)
ok("the part becomes two keys", [(k["t"], k["x"], k.get("w", 0)) for k in keys] == [(0, .3, 0), (5, .3, 1), (8, .8, 0), (12, .4, 0)], str(keys))
ok("the window waits, then is in place", [round(tracking.window_center(keys, t, .3), 2) for t in (1, 6, 8, 11)] == [.3, .3, .8, .8])
ok("moments in the clip", tracking.whole_spans(keys, 2, 10) == [(3, 6, 0, 0)])
ok("a clip that starts inside the part", tracking.whole_spans(keys, 6, 10) == [(0, 2, 0, 0)])
ok("a clip that ends inside the part", tracking.whole_spans(keys, 0, 7) == [(5, 7, 0, 0)])
ok("a clip after the part", tracking.whole_spans(keys, 9, 5) == [])
ok("only the whole picture", tracking.only_whole(keys, 5.5, 2) and not tracking.only_whole(keys, 4, 3))
old = [{"t": 1.0, "x": .3, "g": .5}, {"t": 4.0, "x": .6, "g": 0.0}]
ok("framing saved by older versions is untouched", tracking.slice_keys(old) == tracking.normalise_keys(old) and tracking.whole_spans(old, 0, 9) == [])

# ------------------------------------------------------------------ 3. a drawn slide, found and rendered
print("\n3) a real clip with a drawn slide")
W = Path(WORK)
bars = "color=c=0xE8E4DA:s=1280x720:r=30," + ",".join(
    f"drawbox=x={x}:y=250:w=200:h=300:color={c}:t=fill" for x, c in ((60, "0xC02020"), (380, "0x20A040"), (700, "0x2050C0"), (1020, "0xE0A000")))
ff("-f", "lavfi", "-i", bars, "-frames:v", "1", "-update", "1", W / "slide.png")
cut, fade = W / "cut.mp4", W / "fade.mp4"
enc = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18"]
ff("-ss", 20, "-t", 3, "-i", VIDEO, "-framerate", 30, "-loop", 1, "-t", 3, "-i", W / "slide.png", "-ss", 60, "-t", 3, "-i", VIDEO, "-filter_complex",
   "[0:v]scale=1280:720,setsar=1,fps=30[a];[1:v]setsar=1,fps=30[b];[2:v]scale=1280:720,setsar=1,fps=30[c];[a][b][c]concat=n=3:v=1:a=0,fps=30[v]", "-map", "[v]", *enc, cut)
ff("-ss", 62, "-t", 12, "-i", VIDEO, "-framerate", 30, "-loop", 1, "-t", 12, "-i", W / "slide.png", "-filter_complex",
   "[0:v]scale=1280:720,setsar=1,fps=30[a];[1:v]setsar=1,fps=30,format=yuva420p,fade=in:st=3:d=1:alpha=1,fade=out:st=8:d=1:alpha=1[b];[a][b]overlay[v]", "-map", "[v]", *enc, fade)
info = {**probe(str(cut)), "has_audio": False}
found = {}
for eng in ("mediapipe", "yunet"):
    r = tracking.analyse(str(cut), info, 0, 9, eng, keep_samples=False)
    found[eng] = r["keys"]
    sp = tracking.whole_spans(r["keys"], 0, 9)
    ok(f"{eng}: the slide is found at the cuts", len(sp) == 1 and abs(sp[0][0] - 3) < .05 and abs(sp[0][1] - 6) < .05 and sp[0][2:] == (0, 0), str(sp))
r = tracking.analyse(str(fade), info, 0, 12, "mediapipe", keep_samples=False)
sp = tracking.whole_spans(r["keys"], 0, 12)
ok("a slide that fades in is found too", len(sp) == 1 and 3 <= sp[0][0] <= 4.3 and 7.8 <= sp[0][1] <= 9.3 and sp[0][2] > 0, str(sp))
fade_keys, fade_span = r["keys"], sp[0] if sp else None

COLOURS = {"red": (192, 32, 32), "green": (32, 160, 64), "blue": (32, 80, 192), "amber": (224, 160, 0)}


def cards(img):
    """How many of the four coloured cards are clearly there."""
    return sum(1 for c in COLOURS.values() if (np.abs(img - np.array(c)).max(axis=2) < 40).sum() > 150)


def make(fmt, keys, name, src=cut, length=9, enlarged=None, **kw):
    out = W / f"{name}.mp4"
    render.render_clip(src=str(src), info=info, start=0, end=length, title="Four cards", words=[{"w": "hello", "s": 3.8, "e": 5.4}], fmt=fmt,
                       show_title=True, outro=False, out_path=out, workdir=W, clip_id=name, crop_keys=keys, enlarged=enlarged,
                       **{"captions": True, **kw})
    return out


keys = found["mediapipe"]
plain = [k for k in tracking.slice_keys(keys)]
with ThreadPoolExecutor(2) as pool:
    made = {f"{n}_{fmt}": pool.submit(make, fmt, k, f"{n}_{fmt}") for fmt in ("creator", "fullbleed", "signature") for n, k in (("new", keys), ("old", plain))}
for fmt in ("creator", "fullbleed", "signature"):
    new, before = made[f"new_{fmt}"].result(), made[f"old_{fmt}"].result()
    ok(f"{fmt}: all four cards are visible", cards(frame(new, 4.5)) == 4 and cards(frame(before, 4.5)) < 4, f"{cards(frame(new, 4.5))}, was {cards(frame(before, 4.5))}")
    d = [float(np.abs(frame(new, t) - frame(before, t)).mean()) for t in (1.0, 2.9, 6.1, 8.0)]
    ok(f"{fmt}: the speaker parts are the same as before", max(d) < 3, str([round(x, 1) for x in d]))
    edge = [c + n / 30 + .02 for c in (3, 6) for n in (-3, -2, -1, 0, 1, 2)]
    want, seen = [cards(frame(cut, t, 480, 270)) == 4 for t in edge], [cards(frame(new, t)) == 4 for t in edge]
    ok(f"{fmt}: it changes on the exact picture", seen == want and True in want and False in want, f"{seen} {want}")
    ok(f"{fmt}: size and length are right", (lambda p: (p["width"], p["height"]) == (1080, 1920) and abs(p["duration"] - 9) < .15)(probe(str(new))))

img = frame(make("creator", keys, "words"), 4.5, 1080, 1920)
quiet = frame(make("creator", keys, "nowords", captions=False), 4.5, 1080, 1920)
yellow = (np.abs(img - np.array((255, 212, 0))).max(axis=2) < 40)
rows = np.where(yellow[1000:].sum(axis=1) > 10)[0] + 1000
red = lambda im: np.where((np.abs(im - np.array(COLOURS["red"])).max(axis=2) < 40).sum(axis=1) > 100)[0]
ok("creator: the captions are below the slide", len(rows) and rows.min() > 1108, f"captions from {rows.min() if len(rows) else None}, card until {red(img).max()}")
ok("creator: without captions the slide is in the middle", abs((red(quiet).min() + red(quiet).max()) / 2 - (960 + (400 - 360) * 1080 / 1280)) < 12, f"{red(quiet).min()}-{red(quiet).max()}")

# the background around a slide: a blurred copy that can be seen behind dark slides, and dim enough for white captions behind bright ones
for name, colour, low, high in (("dark", "0x1B2727", 26, 60), ("white", "0xFFFFFF", 90, 150)):
    ff("-f", "lavfi", "-i", f"color=c={colour}:s=1280x720:r=30:d=2", *enc, W / f"{name}.mp4")
    back = float(frame(make("creator", [{"t": 0, "x": .5, "g": 0, "w": 1}], f"back_{name}", W / f"{name}.mp4", 2, captions=False), 1)[20:100].mean())
    ok(f"the background around a {name} slide", low <= back <= high, f"{back:.0f}")

if fade_span:
    out = make("fullbleed", fade_keys, "fade_out", fade, 12)
    a, b, fi, fo = fade_span
    ok("soft change: whole in the middle, speaker at both ends", cards(frame(out, (a + b) / 2)) == 4 and cards(frame(out, 1)) == 0 and cards(frame(out, 11)) == 0)
    x = [frame(out, a + fi * p) for p in (-.2, .5, 1.3)]
    ok("soft change: halfway it is a mix", np.abs(x[1] - x[0]).mean() > 3 and np.abs(x[2] - x[1]).mean() > 3, f"{np.abs(x[1]-x[0]).mean():.1f} {np.abs(x[2]-x[1]).mean():.1f}")

two = [{"t": 0, "x": .3, "g": 0}, {"t": 1, "x": .3, "g": .4, "w": 1}, {"t": 2.2, "x": .3, "g": .4}, {"t": 6.6, "x": .3, "g": .4, "w": 1}, {"t": 7.6, "x": .3, "g": .4}]
out = make("fullbleed", two, "two")
w = make("fullbleed", [{"t": 0, "x": .5, "g": 0, "w": 1}], "always")
near = lambda t: float(np.abs(frame(out, t) - frame(w, t)).mean())
ok("two soft parts in one clip", near(1.8) < 1.5 and near(7.3) < 1.5 and near(.6) > 3 and near(4) > 3 and near(8.5) > 3, str([round(near(t), 1) for t in (.6, 1.8, 4, 7.3, 8.5)]))
ok("the whole picture for a complete clip", cards(frame(w, 4.5)) == 4)

# the AI upscaler replaces the slice of the speaker; the slide must still come from the source (a stand-in slice, no upscaling)
ff("-f", "lavfi", "-i", "color=c=0x00FFFF:s=608x1080:r=30:d=9", *enc, W / "slice.mp4")
for fmt in ("creator", "signature"):
    out = make(fmt, keys, f"ai_{fmt}", enlarged={"path": str(W / "slice.mp4"), "width": 608, "height": 1080})
    mid = frame(out, 2)[240, 135]
    ok(f"{fmt}: with an enlarged slice the slide comes from the source", cards(frame(out, 4.5)) == 4 and mid[0] < 60 and mid[1] > 180, str(mid))
render.render_preview(src=str(cut), info=info, start=0, end=9, title="", words=[], fmt="creator", captions=False, show_title=False,
                      out_path=W / "pv.jpg", workdir=W, name="pv", crop_keys=keys, at=4.5)
ok("the small preview shows the whole slide too", cards(frame(W / "pv.jpg", 0)) == 4)

# ------------------------------------------------------------------ 4. through the app
print("\n4) through the app")
sound = W / "upload.mp4"
ff("-i", cut, "-ss", 20, "-t", 9, "-i", VIDEO, "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-shortest", sound)


def job(jid): return requests.get(f"{B}/api/jobs/{jid}", timeout=60).json()


def wait(jid, cond, t=600):
    s = time.time()
    while time.time() - s < t * PATIENCE:
        j = job(jid)
        if cond(j):
            return j
        time.sleep(.4)
    raise SystemExit(f"TIMEOUT {j['status']} {j['message']}")


with open(sound, "rb") as f:
    jid = requests.post(B + "/api/jobs", data={"options": json.dumps({"provider": "deepseek", "format": "fullbleed", "clip_length": "short", "whisper_model": "tiny"})},
                        files={"file": ("slides.mp4", f, "video/mp4")}, timeout=120).json()["id"]
j = wait(jid, lambda j: j["status"] in ("ready", "error"))
if not j["clips"]:
    requests.post(f"{B}/api/jobs/{jid}/clips", json={"start": 0, "end": 8.8, "title": "Slide", "format": "fullbleed"}, timeout=60)
    j = wait(jid, lambda j: j["clips"] and j["clips"][0]["status"] in ("ready", "error"))
cid = j["clips"][0]["id"]
url = f"{B}/api/jobs/{jid}/clips/{cid}"


def clip(): return next(c for c in job(jid)["clips"] if c["id"] == cid)


def put(body):
    v = clip()["version"]
    r = requests.put(url + "/crop", json=body, timeout=60)
    if r.status_code == 200:
        wait(jid, lambda j: clip()["status"] in ("ready", "error") and clip()["version"] > v)
    return r


requests.patch(url, json={"start": 0.0, "end": 8.8, "crop": {"mode": "auto", "keys": []}}, timeout=60)
time.sleep(1)
wait(jid, lambda j: clip()["status"] in ("ready", "error"))
c = clip()
video = f"{DATA}/{jid}/clips/{cid}.mp4"
ok("by itself: the clip shows the whole slide", c["status"] == "ready" and any(k.get("w") for k in c["crop"]["keys"]) and cards(frame(video, 4.5)) == 4, str(c["crop"]["keys"]))
r = put({"mode": "center", "keys": []})
ok("Centre still cuts the slide", r.status_code == 200 and cards(frame(video, 4.5)) < 4)
r = put({"mode": "whole", "keys": []})
ok("Whole picture can be chosen by hand", r.status_code == 200 and clip()["crop"] == {"mode": "whole", "keys": []} and cards(frame(video, 4.5)) == 4)
ok("and it is not looked at again for a speaker", clip()["crop"]["mode"] == "whole")
ai = requests.get(url + "/upscale", timeout=60).json()
ok("AI upscale is not offered for a whole-picture clip", ai["useful"] is False and "whole picture" in ai["reason"], ai.get("reason", ""))
r = put({"mode": "manual", "keys": [{"t": 0, "x": .3, "g": 0}, {"t": 3, "x": .3, "g": 0, "w": 1}, {"t": 6, "x": .6, "g": .6}]})
ok("a whole-picture point is saved and drawn", r.status_code == 200 and [k.get("w") for k in clip()["crop"]["keys"]] == [None, 1, None] and cards(frame(video, 4.5)) == 4 and cards(frame(video, 2)) == 0)
p = requests.get(url + "/preview/creator.jpg?at=4.5", timeout=120)
(W / "p.jpg").write_bytes(p.content)
ok("the preview in the panel shows it", cards(frame(W / "p.jpg", 0)) == 4)

print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
for f in FAIL:
    print("  FAILED:", f)
sys.exit(1 if FAIL else 0)
