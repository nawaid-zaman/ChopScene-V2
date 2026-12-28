"""The preset designs: fonts, how the words are cut into phrases, and real clips in every design with ordinary and awkward input."""
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from common import ROOT, VIDEO, WORK

import cv2
import numpy as np

from app import render, upscale
from app.ffutil import probe

P = render.presets
W = Path(WORK)
PASS, FAIL = [], []
INFO = probe(VIDEO)
ALL = [p["id"] for p in P.PRESETS]
FULL = ["highlighter", "wavecut", "letterwindow", "quietluxe"]      # one of every kind goes through all the cases, the others through the hardest one


def ok(name, cond, extra=""):
    (PASS if cond else FAIL).append(name)
    print(("  PASS  " if cond else "  FAIL  ") + name + (f"  [{ascii(extra)}]" if extra != "" else ""), flush=True)


def say(text, start=.2, step=.34, pause=0.0):
    out, t = [], start
    for w in text.split():
        out.append({"w": w, "s": round(t, 2), "e": round(t + step * .9, 2)})
        t += step + (pause if w[-1] in ".?!" else 0)
    return out


def frame(video, t):
    c = cv2.VideoCapture(str(video))
    c.set(cv2.CAP_PROP_POS_MSEC, t * 1000)
    good, img = c.read()
    c.release()
    return img.astype(int) if good else None


def make(fmt, name, *, words=None, title="The most powerful person in any room", src=VIDEO, info=INFO, length=5.0, **kw):
    out = W / f"{name}.mp4"
    render.render_clip(**{"src": str(src), "info": info, "start": 0, "end": length, "title": title, "words": say("People are drawn to you in that way. If you step back they come.") if words is None else words,
                          "fmt": fmt, "captions": True, "show_title": True, "outro": False, "out_path": out, "workdir": W, "clip_id": name, "threads": 3, **kw})
    return out


print("== the list")
ids = [f["id"] for f in render.FORMATS]
ok("every design has a builder, a group, a tagline and its own id", len(ids) == len(set(ids)) and all(f["id"] in render.BUILDERS and f["group"] and f["tagline"] for f in render.FORMATS), ids)
ok("every preset design has a picture for the picker", all((ROOT / "web" / "designs" / f"{i}.webp").exists() for i in ALL))
ok("Creator Pop stays first", ids[0] == "creator")

print("== fonts")
bad = []
for f in sorted(P.FONTS.glob("*.ttf")):
    x = P.Face(f)
    if not x.has("Powerful, people's 100%?!") or not x.outline("Agé&") or not .8 < x.up + x.down < 2:
        bad.append(f.name)
ok("every font can be read", not bad and len(list(P.FONTS.glob("*.ttf"))) > 0, bad)
legal = (P.FONTS / "LICENSE-OFL.txt").read_text(encoding="utf-8") + (P.FONTS / "LICENSE-APACHE.txt").read_text(encoding="utf-8")
ok("every font is in the licence files", all(f.name in legal for f in P.FONTS.glob("*.ttf")))

print("== phrases")
f = P.face("BricolageGrotesque-ExtraBold")
talk = say("People are drawn to you in that way. If you're always, like, in their face trying to get them to talk to you, but you're stepping back "
           "and you're the one kind of inside your own body and commanding, they're going to come to you. Yes. Donaudampfschifffahrtsgesellschaftskapitänsmütze is long.", pause=.3)
for lines, width, most in ((2, 900, 8), (1, 940, 6)):
    ps = P.phrases(talk, f, 96, -.025, width=width, lines=lines, most=most)
    said = [w["w"] for p in ps for ln in p["lines"] for w in ln]
    ok(f"{lines} line(s): no word is lost or moved", said == [P._clean(w["w"]) for w in talk])
    ok(f"{lines} line(s): every line fits", all(f.width(" ".join(w["w"] for w in ln), p["px"], -.025) <= width + 1 for p in ps for ln in p["lines"]))
    alone = [p for p in ps if sum(map(len, p["lines"])) == 1]
    ok(f"{lines} line(s): no single word is left behind", all(p["lines"][0][0]["w"] in ("Yes", "Donaudampfschifffahrtsgesellschaftskapitänsmütze") or f.width(p["lines"][0][0]["w"], 96) > 500 for p in alone),
       [p["lines"][0][0]["w"] for p in alone])
    ok(f"{lines} line(s): phrases never overlap", all(a["until"] <= b["s"] + 1e-6 for a, b in zip(ps, ps[1:])))
ok("no words, no phrases", P.phrases([], f, 96, 0, width=900) == [])

print("== clips")
arabic = say("الناس ينجذبون إليك بهذه الطريقة عندما تتراجع قليلا")
jobs = {}
tall = W / "tall.mp4"
subprocess.run(["ffmpeg", "-y", "-v", "error", "-t", "4", "-i", str(VIDEO), "-vf", "crop=360:720,scale=540:1080", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", str(tall)], check=True)
slide = [{"t": 0, "x": .5, "g": 0, "w": 1}]
with ThreadPoolExecutor(2) as pool:
    for d in FULL:
        jobs[d, "plain"] = pool.submit(make, d, f"{d}_plain")
        jobs[d, "bare"] = pool.submit(make, d, f"{d}_bare", captions=False, show_title=False, length=3.0)
        jobs[d, "odd"] = pool.submit(make, d, f"{d}_odd", words=say("{\\b1}WWWWWWWWWWWWWWWWWWWWWWWWWWWWWW 100% a 😀 \\N done"), title="{\\i1}Odd: 50% \\N \"title\" 😀", length=4.0)
        jobs[d, "arabic"] = pool.submit(make, d, f"{d}_arabic", words=arabic, title="أقوى شخص في الغرفة", length=4.0)
        jobs[d, "tall"] = pool.submit(make, d, f"{d}_tall", src=tall, info=probe(tall), length=3.5)
        jobs[d, "slide"] = pool.submit(make, d, f"{d}_slide", crop_keys=slide, length=4.0)
        jobs[d, "moving"] = pool.submit(make, d, f"{d}_moving", crop_keys=[{"t": 0, "x": .3, "g": 0}, {"t": 1.5, "x": .7, "g": .8}], length=4.0)
    for (d, what), job in jobs.items():
        try:
            out = job.result()
            p = probe(out)
            want = {"plain": 5.0, "bare": 3.0, "tall": 3.5}.get(what, 4.0)
            ok(f"{d}, {what}: 1080 x 1920, right length, with sound", (p["width"], p["height"]) == (1080, 1920) and abs(p["duration"] - want) < .15 and p["has_audio"], (p["width"], p["height"], p["duration"]))
        except Exception as exc:
            ok(f"{d}, {what}: renders", False, str(exc)[-300:])
for d in FULL:
    a, b = frame(W / f"{d}_plain.mp4", 4.4), frame(W / f"{d}_bare.mp4", 2.9)
    ok(f"{d}: the last frame is not black", b is not None and b.mean() > 5)
    ass = (W / f"{d}_plain.ass").read_text(encoding="utf-8")
    used = set(re.findall(r"\\fn([^\\}]+)", ass))
    ok(f"{d}: it uses ChopScene's own fonts", used and used <= {P.Face(x).family for x in P.FONTS.glob("*.ttf")}, used)
    ok(f"{d}: Arabic words keep their order around the coloured one", "\\fe-1" in (W / f"{d}_arabic.ass").read_text(encoding="utf-8"))
    xs = [(float(m[1]), m[2]) for m in re.finditer(r"\\an7\\pos\((-?[\d.]+),[\d.]+\)\\fn[^}]*\}(\S+)", (W / f"{d}_odd.ass").read_text(encoding="utf-8"))]
    ok(f"{d}: very long words stay on the screen", all(x > 20 for x, _ in xs), min(xs, default=""))

print("== every caption design, on a plain grey video")
grey = W / "grey.mp4"
subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=0x808080:s=1280x720:r=30:d=5", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-shortest", "-c:v", "libx264", "-c:a", "aac", str(grey)], check=True)
HARD = say("{\\b1}WWWWWWWWWWWWWWWWWWWWWWWWWW 100% \\N it is extraordinarily", step=.3) + [{"w": "no.", "s": 1.95, "e": 2.0}, {"w": "Yes!", "s": 2.0, "e": 2.02}]


def touched(img, plain, x0, x1):
    return float((np.abs(img[:, x0:x1] - plain[:, x0:x1]).max(axis=2) > 40).mean())


def hard(d):
    info = probe(grey)
    a = make(d, f"{d}_hard", src=grey, info=info, words=HARD, length=2.6)
    b = make(d, f"{d}_none", src=grey, info=info, words=[], length=0.6)
    return [frame(a, t) for t in (.45, .75, 1.05, 1.35, 1.65, 1.9, 2.3)], frame(b, .3)


with ThreadPoolExecutor(2) as pool:
    for d, job in {d: pool.submit(hard, d) for d in ALL if d not in FULL}.items():
        try:
            shots, plain = job.result()
        except Exception as exc:
            ok(f"{d}: renders", False, str(exc)[-300:])
            continue
        ok(f"{d}: the words are there", sum(touched(s, plain, 100, 980) > .0008 for s in shots) >= 5, [round(touched(s, plain, 100, 980), 3) for s in shots])
        edges = [max(touched(s, plain, 0, 14), touched(s, plain, 1066, 1080)) for s in shots]
        ok(f"{d}: nothing runs off the screen", sum(e > .004 for e in edges) <= 1, [round(e, 3) for e in edges])
        used = set(re.findall(r"\\fn([^\\}]+)", (W / f"{d}_hard.ass").read_text(encoding="utf-8")))
        ok(f"{d}: it uses ChopScene's own fonts", used and used <= {P.Face(x).family for x in P.FONTS.glob("*.ttf")}, used)

print("== the topic in the letters")
for t in ("Sleep wins", "The most powerful person in any room", "How stepping back makes other people want to come to you today", "I", "A very long title that goes on and on and on until nobody can remember how it started or why"):
    t0 = time.time()
    s = P.letter_lines(t)
    left = min(px * r[1] + r[3] for r in s["rows"] for c in r[0] for px in [c[0][0]] + [e[0] for _, e in c[1:]])
    right = max(px * r[1] + r[3] for r in s["rows"] for c in r[0] for px in [c[0][0]] + [e[0] for _, e in c[1:]])
    top = min(py * r[2] + r[4] for r in s["rows"] for c in r[0] for py in [c[0][1]] + [e[1] for _, e in c[1:]])
    ok(f"{len(t.split())} words fit the screen and are worked out quickly", left >= 45 and right <= 1035 and top > 150 and max(r[4] for r in s["rows"]) < 1500 and time.time() - t0 < 4,
       (round(left), round(right), round(top), round(max(r[4] for r in s["rows"])), round(time.time() - t0, 2)))
v = W / "letterwindow_plain.mp4"
orange = [float((np.abs(frame(v, t) - np.array([28, 74, 255])).max(axis=2) < 30).mean()) for t in (.1, 1.0, 2.9)]
ok("orange with letters first, only the video afterwards", orange[0] > .4 and orange[1] > .4 and orange[2] < .01, [round(x, 2) for x in orange])
ok("without a title it starts with the video", float((np.abs(frame(W / "letterwindow_bare.mp4", .1) - np.array([28, 74, 255])).max(axis=2) < 30).mean()) < .01)

print("== AI upscale knows the picture's shape")
wide = {"width": 1280, "height": 720}
r = upscale.region(wide, "wavecut", render.CROPPING)
ok("Wave Cut enlarges the slice it shows", r["kind"] == "window" and abs(r["w"] / r["h"] - 1080 / 1260) < .01 and abs(r["factor"] - 1.75) < .01, r)
ok("the designs that fill the screen as before", upscale.region(wide, "highlighter", render.CROPPING) == upscale.region(wide, "creator", render.CROPPING) == {"kind": "window", "w": 404, "h": 720, "factor": 1920 / 720})

print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
sys.exit(1 if FAIL else 0)
