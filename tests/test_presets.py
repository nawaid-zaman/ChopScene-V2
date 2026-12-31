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

from app import cancel, cutout, render, upscale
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
    return img.astype(np.int16) if good else None


def make(fmt, name, *, words=None, title="The most powerful person in any room", src=VIDEO, info=INFO, length=5.0, **kw):
    out = W / f"{name}.mp4"
    render.render_clip(**{"src": str(src), "info": info, "start": 0, "end": length, "title": title, "words": say("People are drawn to you in that way. If you step back they come.") if words is None else words,
                          "fmt": fmt, "captions": True, "show_title": True, "outro": False, "out_path": out, "workdir": W, "clip_id": name, "threads": 3, **kw})
    return out


print("== the list")
ids = [f["id"] for f in render.FORMATS]
best = sorted((f for f in render.FORMATS if f["featured"]), key=lambda f: f["featured"])
ok("nine featured designs, in the order of the list, the standard design first, each also in its own group",
   [f["id"] for f in best] == render.presets.FEATURED and len(best) == 9 and best[0]["id"] == "creator" and all(f["group"] != "Featured" for f in render.FORMATS))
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

print("== every other design, on a plain grey video")
grey = W / "grey.mp4"
subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=0x808080:s=1280x720:r=30:d=5", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-shortest", "-c:v", "libx264", "-c:a", "aac", str(grey)], check=True)
HARD = say("{\\b1}WWWWWWWWWWWWWWWWWWWWWWWWWW 100% \\N it is extraordinarily", step=.3) + [{"w": "no.", "s": 1.95, "e": 2.0}, {"w": "Yes!", "s": 2.0, "e": 2.02}]


def touched(img, plain, x0, x1):
    return float((np.abs(img[:, x0:x1] - plain[:, x0:x1]).max(axis=2) > 40).mean())


WHOLE = {"glitchcut", "blackoutword", "speechbubble", "liquidchrome", "popcutout", "freezepaint", "behindspeaker", "ghostwords"}               # here the words change the whole picture, also at its edges


def hard(d):
    """How much of the picture the words change, in the middle and at the edges, against the same clip without any."""
    info, at = probe(grey), (.45, .75, 1.05, 1.35, 1.65, 1.9, 2.3)
    a = make(d, f"{d}_hard", src=grey, info=info, words=HARD, length=2.6)
    b = make(d, f"{d}_none", src=grey, info=info, words=[], length=2.6)
    middle, edges = [], []
    for t in at:
        s, n = frame(a, t), frame(b, t)
        middle.append(round(touched(s, n, 100, 980), 4))
        edges.append(round(max(touched(s, n, 0, 14), touched(s, n, 1066, 1080)), 3))
    return middle, edges


with ThreadPoolExecutor(2) as pool:
    for d, job in {d: pool.submit(hard, d) for d in ALL if d not in FULL}.items():
        try:
            middle, edges = job.result()
        except Exception as exc:
            ok(f"{d}: renders", False, str(exc)[-300:])
            continue
        ok(f"{d}: the words are there", sum(m > .0008 for m in middle) >= 5, middle)
        ok(f"{d}: nothing runs off the screen", d in WHOLE or sum(e > .004 for e in edges) <= 1, edges)
        letters = "".join(x.read_text(encoding="utf-8") for x in (W / f"{d}_hard.ass", W / f"{d}_hard_mask.ass") if x.exists())       # in front of and behind the speaker
        used = set(re.findall(r"\\fn([^\\}]+)", letters))
        ok(f"{d}: it uses ChopScene's own fonts", used and used <= {P.Face(x).family for x in P.FONTS.glob("*.ttf")}, used)

print("== the word collage and words on slides")
C = P.presets_cutout
talk = [{"w": x, "s": i * .3, "e": i * .3 + .25} for i, x in enumerate("Do you feel small next to a very powerful person? I know this well because I meet them often. Kissinger -like people, for example, are strategizing all day.".split())]
cs = C.sheets(talk, 1.3)
ok("collage: no word is lost", " ".join(w["w"] for c in cs for w in c["words"]).replace("Kissinger-like", "Kissinger -like").split() == [x["w"].rstrip(".,") for x in talk], cs)
ok("collage: a question and its answer are never mixed", not any(w["end"] == "?" for c in cs for w in c["words"][:-1]))
B, T = P.face("Anton-Regular"), P.face("PlayfairDisplay-SemiBoldItalic")
for name, ws in {"a sentence": cs[0]["words"], "one word": [{"w": "Yes", "s": 0, "e": 1}], "a very long word": [{"w": "W" * 40, "s": 0, "e": 1}], "only small words": [{"w": x, "s": 0, "e": 1} for x in ("it", "is", "a")]}.items():
    spots, high = C.collage(ws, B, T, 1110, 500)
    ok(f"collage, {name}: every word is there and it fits", len(spots) == len(ws) and 0 < high <= 501 and all(abs(x) <= 556 and 0 < foot <= high + 1 for _, _, x, foot, _, _ in spots), (high, [s[2:4] for s in spots]))
runs, on = C.on_slides(talk, {"whole": [(3.0, 4.0, 0, .3)]})
ok("words on a slide are kept apart from the others", len(runs) == 2 and len(on) == 1 and sum(map(len, runs)) + len(on[0][1]) == len(talk) and all(2.85 <= w["s"] <= 4.3 for w in on[0][1]))

print("== cutting out the speaker")
w, h = 288, 512
yy, xx = np.mgrid[0:h, 0:w]


def person(x, bright=1.0):
    """A simple drawn person on a wall."""
    im = np.full((h, w, 3), (70, 90, 110), np.float32)
    im[((xx - x) / 95) ** 2 + ((yy - 470) / 200) ** 2 < 1] = (40, 60, 130)
    im[(abs(xx - x) < 20) & (yy > 210) & (yy < 300)] = (200, 160, 135)
    im[((xx - x) / 42) ** 2 + ((yy - 190) / 56) ** 2 < 1] = (222, 180, 155)
    im[((xx - x) / 45) ** 2 + ((yy - 158) / 38) ** 2 < 1] = (50, 35, 30)
    for dx in (-15, 15):
        im[((xx - x - dx) / 6) ** 2 + ((yy - 190) / 4) ** 2 < 1] = (30, 25, 25)
    return (cv2.GaussianBlur(im, (0, 0), 1) * bright).clip(0, 255).astype(np.uint8)


class Fake:
    """Stands in for the model: the 'person' is whatever is brighter than the wall. `blink` = calls that see nobody's left half."""
    def __init__(self, blink=()):
        self.n, self.blink = 0, blink

    def run(self, _, feed):
        x = feed["input"][0]
        m = (x[0] > 0).astype(np.float32)
        if self.n in self.blink:
            m[:, :144] = 0
        self.n += 1
        return [m[None, None]]


def ball(i, n=1):
    im = np.full((h, w, 3), 40, np.uint8)
    cv2.circle(im, (100 + 2 * i, 200), 60, (230, 230, 230), -1)
    return im


def track(pictures, session):
    tr, out = cutout._Tracker(session, w, h), []
    for i, p in enumerate(pictures):
        out += list(tr.add(i, p))
    return out + list(tr.end())


for n in (1, 2, 3, 4, 5, 7, 20):
    ok(f"{n} pictures give {n} masks", len(track([ball(i) for i in range(n)], Fake())) == n)
masks = track([ball(i) for i in range(20)], Fake())
ok("between two looks the mask moves along", all(np.abs(m - (ball(i)[..., 0] > 128)).mean() < .012 for i, m in enumerate(masks)), max(round(float(np.abs(m - (ball(i)[..., 0] > 128)).mean()), 4) for i, m in enumerate(masks)))
blinked = track([ball(0) for i in range(20)], Fake(blink=(3,)))
ok("a mask that blinks once is repaired", max(np.abs(m - (ball(0)[..., 0] > 128)).mean() for m in blinked) < .01)
empty = np.full((h, w, 3), 40, np.uint8)
shots = [ball(0)] * 8 + [255 - ball(0) // 4 * 3] * 8
cutm = track(shots, Fake())
ok("a new camera shot starts at once, nothing is mixed", len(cutm) == 16 and np.abs(cutm[7] - (shots[7][..., 0] > 127.5)).mean() < .01 and np.abs(cutm[8] - (shots[8][..., 0] > 127.5)).mean() < .01)
ok("with nobody in the picture all of it stays visible", all(m.min() == 1 for m in track([empty] * 7, Fake())))



def waving(i, thing=(222, 180, 155)):
    """The drawn person with a hand beside them that moves up and down, not connected to the body."""
    im = person(120)
    cv2.circle(im, (250, 150 + round(40 * np.sin(i / 5))), 22, thing, -1)
    return im


class Forgets(Fake):
    """A model that sees the hand only now and then."""
    def run(self, _, feed):
        r, g, b = feed["input"][0]
        skin = (r > .55) & (g > .25) & (b > .05)
        body = np.zeros_like(skin)
        body[:, :215] = (np.abs(r - (70 / 127.5 - 1)) > .1)[:, :215]
        self.n += 1
        return [(body | (skin & (self.n % 3 == 0))).astype(np.float32)[None, None]]


def hand_share(pictures, hands):
    tr, out = cutout._Tracker(Forgets(), w, h), []
    tr = cutout._Hands(tr) if hands else tr
    for i, p in enumerate(pictures):
        out += list(tr.add(i, p))
    out += list(tr.end())
    return len(out), [float(m[150 + round(40 * np.sin(i / 5)), 250]) for i, m in enumerate(out)], out


moving = [waving(i) for i in range(60)]
n0, without, _ = hand_share(moving, False)
n1, filled, _ = hand_share(moving, True)
ok("a hand that the model loses is put back", n0 == n1 == 60 and np.mean(without) < .6 and min(filled) > .9, (round(np.mean(without), 2), round(min(filled), 2)))
_, blue, _ = hand_share([waving(i, (90, 130, 230)) for i in range(60)], True)
ok("something moving in another colour is not taken for a hand", max(blue) < .1, max(blue))
_, still_hand, _ = hand_share([waving(0) for _ in range(40)], True)
ok("something skin-coloured that never moves is not added", np.mean(still_hand) < .6, round(np.mean(still_hand), 2))
for n in (1, 2, 5, 18, 19, 40):
    ok(f"{n} pictures still give {n} masks", hand_share(moving[:n], True)[0] == n)

vid = W / "person.mp4"
v = cv2.VideoWriter(str(vid), cv2.VideoWriter_fourcc(*"mp4v"), 30, (w, h))
for i in range(45):
    v.write(person(130 + i // 2)[..., ::-1])
v.release()
got = cutout.make(["-i", str(vid)], "null", 1.5, W / "m.mkv", w=w, h=h)
c = cv2.VideoCapture(str(W / "m.mkv"))
seen = []
while True:
    good, im = c.read()
    if not good:
        break
    seen.append(im[..., 0])
c.release()
ok("one mask for every picture", len(seen) == 45, len(seen))
ok("the real model finds the head and leaves the wall out", seen and seen[20][190, 140] > 200 and seen[20][40:100].mean() < 30 and seen[20][60:250, :50].mean() < 40, seen and (int(seen[20][190, 140]), round(float(seen[20][40:100].mean())), round(float(seen[20][60:250, :50].mean()))))
ok("it says how bright the person is", 30 < got["light"] < 220, got["light"])
part = cutout.make(["-i", str(vid)], "null", 1.5, W / "m2.mkv", w=w, h=h, spans=[(.5, .9)], whole=[(1.2, 9, 0, 0)])
c = cv2.VideoCapture(str(W / "m2.mkv"))
mean = []
while True:
    good, im = c.read()
    if not good:
        break
    mean.append(float(im.mean()))
c.release()
ok("only the seconds that are needed, and all white while a slide is shown", len(mean) == 45 and max(mean[:14]) < 2 and 20 < mean[20] < 240 and max(mean[29:35]) < 2 and min(mean[37:]) > 250, [round(x) for x in mean[::5]])
ends = []
old = cancel.check
try:
    cancel.check = lambda: (_ for _ in ()).throw(cancel.Cancelled())
    cutout.make(["-i", str(vid)], "null", 1.5, W / "m3.mkv", w=w, h=h)
except cancel.Cancelled:
    ends.append("cancelled")
finally:
    cancel.check = old
ok("Cancel stops it and leaves no file behind", ends == ["cancelled"] and not (W / "m3.mkv").exists())
steps = []
make("popcutout", "cut_progress", src=VIDEO, words=say("People are drawn to you."), length=2.0, on_progress=steps.append)
ok("the progress bar only goes forward, to the end", steps == sorted(steps) and steps[-1] > .95 and any(.1 < s < .7 for s in steps), [round(s, 2) for s in steps[::4]])
with ThreadPoolExecutor(2) as pool:
    cut = {(d, what): pool.submit(make, d, f"{d}_{what}", length=2.5, **{"words": say("Somebody always remembers people who are calm.", step=.25), **more})
           for d in sorted(P.CUTOUT) for what, more in {"bare": {"captions": False, "show_title": False}, "slide": {"crop_keys": slide}, "arabic": {"words": arabic}}.items()}
    for (d, what), job in cut.items():
        try:
            p = probe(job.result())
            ok(f"{d}, {what}: 1080 x 1920, right length", (p["width"], p["height"]) == (1080, 1920) and abs(p["duration"] - 2.5) < .15, (p["width"], p["height"], p["duration"]))
        except Exception as exc:
            ok(f"{d}, {what}: renders", False, str(exc)[-300:])
ok("no mask files are left behind", not list(W.glob("*_matte.mkv")))
ok("the model's licence is there", (ROOT / "models" / "LICENSE-modnet.txt").exists())
freeze = P.presets_cutout.moments(say("People are always drawn to somebody who is calm and quiet in every room they enter today.", step=.4), 7.0)
ok("the picture freezes on a strong word, not in the first second, never twice at once", freeze and freeze[0]["a"] >= 1.2 and all(a["b"] < b["a"] for a, b in zip(freeze, freeze[1:])) and all(s["a"] < s["b"] <= 7.0 for s in freeze), [(s["a"], s["b"]) for s in freeze])

print("== a ten minute clip, in every design")
FLOW = "People always remember somebody who never stays calm. You really should think about seven important reasons, because nobody listens to angry leaders!".split()
MANY = [{"w": FLOW[i % len(FLOW)], "s": round(i * .32, 2), "e": round(i * .32 + .28, 2)} for i in range(1870)]
TURNS = [{"t": i * 2.0, "x": .3 + .4 * (i % 2), "g": 0 if i % 3 else .8} for i in range(300)]
hour = W / "long.mp4"
subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "color=c=0x808080:s=640x360:r=30:d=4", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-shortest", "-c:v", "libx264", "-c:a", "aac", str(hour)], check=True)


def long_one(d):
    """One small picture is enough: ffmpeg reads the whole graph first. The mask is a white one, that is quick."""
    out = W / f"{d}_long.jpg"
    render.render_preview(src=str(hour), info={**probe(hour), "duration": 600.0}, start=0, end=598, title="Ten minutes", words=MANY, fmt=d, captions=True, show_title=True,
                          out_path=out, workdir=W, name=f"{d}_long", at=1.0, crop_keys=TURNS)
    return out


def white(inputs, crop, dur, out, *, w, h, **_):
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"color=white:s={w}x{h}:r=30:d=3,format=gray", "-c:v", "ffv1", str(out)], check=True)
    return {"path": str(out), "light": 110.0}


real, cutout.make = cutout.make, white
with ThreadPoolExecutor(2) as pool:
    for d, job in {d: pool.submit(long_one, d) for d in ids}.items():
        try:
            ok(f"{d}: works", job.result().stat().st_size > 500)
        except Exception as exc:
            ok(f"{d}: works", False, str(exc)[:150] + " ... " + str(exc)[-150:])
cutout.make = real
ok("no long command file is left behind", not list(W.glob("*_graph.txt")))

print("== awkward titles, in every design that shows one")
TITLES = ["I", "Sleep wins", "How stepping back and staying quiet makes other people want to come to you today and tomorrow", "Donaudampfschifffahrtsgesellschaftskapit\u00e4nsm\u00fctze",
          "{\\i1}Odd: 50% \\N \"title\" \U0001f600", "\u0623\u0642\u0648\u0649 \u0634\u062e\u0635 \u0641\u064a \u0627\u0644\u063a\u0631\u0641\u0629"]
titled = [f["id"] for f in render.FORMATS if f["title"] and f["id"] in ALL]


def wide_text(text):
    """How far the title's lines reach to the left and right, from their fonts and places."""
    faces = {P.Face(x).family: P.Face(x) for x in P.FONTS.glob("*.ttf")}
    out = []
    for m in re.finditer(r"\{\\an([45])\\(?:pos|move)\(([^)]*)\)\\fn([^\\}]+)\\fs([\d.]+)[^}]*?\\fsp(-?[\d.]+)[^}]*\}([^\n{]+)", text):
        xs = [float(v) for v in m[2].split(",")]
        x, fc = xs[2] if len(xs) > 2 else xs[0], faces[m[3]]
        w = fc.width(m[6], float(m[4]) / (fc.up + fc.down)) + float(m[5]) * len(m[6])
        out.append((x, x + w) if m[1] == "4" else (x - w / 2, x + w / 2))
    return out


for d in titled:
    bad = []
    for i, t in enumerate(TITLES):
        for captions in (True, False):
            try:
                render._compose(info=INFO, start=0, end=6, title=t, words=say("People are drawn to you."), fmt=d, captions=captions, show_title=True, workdir=W, name=f"t_{d}")
                if d != "crossedtape" and i < 4:                       # there the title runs along the tape
                    spans = wide_text((W / f"t_{d}.ass").read_text(encoding="utf-8"))
                    bad += [(i, round(a), round(b)) for a, b in spans if a < 12 or b > 1068][:2]
            except Exception as exc:
                bad.append((i, repr(exc)[:200]))
    ok(f"{d}: every title fits", not bad, bad[:4])


def slide_and_title(d):
    out = W / f"{d}_long.jpg"
    render.render_preview(src=str(VIDEO), info=INFO, start=0, end=4, title=TITLES[2], words=say("People are drawn to you."), fmt=d, captions=True, show_title=True, out_path=out, workdir=W, name=f"{d}_long", crop_keys=slide)
    return cv2.imread(str(out))


with ThreadPoolExecutor(2) as pool:
    for d, job in {d: pool.submit(slide_and_title, d) for d in ALL if d not in FULL}.items():
        try:
            im = job.result()
            ok(f"{d}: a slide shown whole and a long title", im is not None and im.mean() > 5)
        except Exception as exc:
            ok(f"{d}: a slide shown whole and a long title", False, str(exc)[-300:])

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
