"""Settings: uploading a logo and a trailing video, choosing a local AI model. Runs inside one process with a stand-in for Ollama."""
import io
import json
import os
import sys
import time
from pathlib import Path

from common import VIDEO, WORK

import cv2
import numpy as np
from fastapi.testclient import TestClient

from app import brand, config, estimate, jobs, main, render, transcribe
from app.ffutil import probe, run_ffmpeg

assert str(brand.DIR).startswith(str(Path(WORK))), brand.DIR
web = TestClient(main.app, base_url="http://localhost:8765", raise_server_exceptions=False)
PASS, FAIL = [], []
INFO = probe(VIDEO)


def ok(name, cond, extra=""):
    (PASS if cond else FAIL).append(name)
    print(("  PASS  " if cond else "  FAIL  ") + name + (f"  [{ascii(extra)}]" if extra != "" else ""), flush=True)


def picture(w, h, ext=".png", alpha=True):
    """A pure green picture, easy to find again in a finished frame."""
    a = np.zeros((h, w, 4 if alpha else 3), np.uint8)
    a[:, :, 1] = 255
    if alpha:
        a[:, :, 3] = 255
    return cv2.imencode(ext, a)[1].tobytes()


def upload(data, name="logo.png"):
    return web.post("/api/logo", files={"file": (name, data, "image/png")})


def logo_place():
    """The place for the logo in the last Signature frame."""
    return cv2.imread(str(Path(WORK) / "sig.jpg"))[75:145, 30:185]


def green_box():
    """Where the logo is in a Signature frame, in clip pixels: left, top, right, bottom. None without a logo."""
    out = Path(WORK) / "sig.jpg"
    render.render_preview(src=VIDEO, info=INFO, start=5, end=15, title="A title", words=[], fmt="signature", captions=False,
                          show_title=True, out_path=out, workdir=Path(WORK), name="sig")
    f = cv2.imread(str(out)).astype(int)[:213]                      # above the video
    ys, xs = np.where((f[:, :, 1] > 150) & (f[:, :, 0] < 90) & (f[:, :, 2] < 90))
    return None if not len(xs) else [int(v) * 3 for v in (xs.min(), ys.min(), xs.max() + 1, ys.max() + 1)]


print("== updates")
ok("a fresh start needs no restart", web.get("/api/config").json()["needs_restart"] is False)
stamp, main._started_with = main._started_with, 1
ok("changed program files ask for a restart", web.get("/api/config").json()["needs_restart"] is True)
main._started_with = stamp

print("== logo")
st = web.get("/api/config").json()["logo"]
ok("starts without a logo", not st["custom"] and not st["available"] and web.get("/api/logo.png").status_code == 404)
ok("a clip without a logo has an empty place there", green_box() is None and logo_place().max() < 40, logo_place().max())
seen = {st["v"]}
for shape, (w, h) in {"wide": (1200, 230), "square": (600, 600), "tall": (300, 900), "very wide": (3000, 100), "tiny": (40, 20)}.items():
    r = upload(picture(w, h))
    ok(f"{shape} logo is accepted", r.status_code == 200 and r.json()["custom"], r.text[:80])
    seen.add(r.json()["v"])
    x1, y1, x2, y2 = green_box()
    ok(f"{shape} logo fits above the title", x1 >= 99 and x2 <= 531 and y1 >= 246 and y2 <= 420, (x1, y1, x2, y2))
    ok(f"{shape} logo keeps its shape", abs((x2 - x1) - (y2 - y1) * w / h) <= max(9, 9 * w / h), f"{(x2 - x1) / (y2 - y1):.2f} vs {w / h:.2f}")
ok("every logo has its own version, so no old picture is shown", len(seen) == 6)
ok("JPG and WebP work", upload(picture(500, 200, ".jpg", False), "l.jpg").status_code == 200 and upload(picture(500, 200, ".webp"), "l.webp").status_code == 200)
half = np.zeros((100, 300, 4), np.uint8)
ok("see-through parts stay see-through", upload(cv2.imencode(".png", half)[1].tobytes()).status_code == 200
   and cv2.imdecode(np.frombuffer(web.get("/api/logo.png").content, np.uint8), cv2.IMREAD_UNCHANGED)[:, :, 3].max() == 0)
good = upload(picture(500, 200)).json()["v"]
bad = {"a text file": b"hello", "an SVG": b"<svg xmlns='http://www.w3.org/2000/svg'/>", "a video": Path(VIDEO).read_bytes()[:200000],
       "a broken PNG": picture(500, 200)[:60], "an empty file": b"", "more than 10 MB": b"\x89PNG\r\n\x1a\n" + b"0" * (10 * 1024 * 1024 + 5),
       "more than 8000 pixels": picture(8100, 10)}
for what, data in bad.items():
    r = upload(data)
    ok(f"{what} is refused with a reason", r.status_code == 400 and len(r.json()["detail"]) > 20, r.json().get("detail"))
ok("a refused file leaves the logo as it was", web.get("/api/config").json()["logo"]["v"] == good)
ok("no half-finished files are left", not [f.name for f in brand.DIR.iterdir() if f.suffix in (".upload", ".tmp")])
for f in brand.DIR.glob("logo_*.png"):
    os.utime(f, (time.time() - 7200,) * 2)
upload(picture(500, 200))
ok("logos no longer used are removed", len(list(brand.DIR.glob("logo_*.png"))) == 1)
ok("another website cannot change it", web.post("/api/logo", files={"file": ("l.png", picture(50, 20))}, headers={"Origin": "https://evil.example"}).status_code == 403)
r = web.delete("/api/logo")
ok("the logo can be removed again", not r.json()["available"] and web.get("/api/logo.png").status_code == 404 and green_box() is None)

print("== designs")


def frame(fmt, texts, title="A title"):
    out = Path(WORK) / f"{fmt}.png"
    says = [{"w": w, "s": 5.0 + i * .6, "e": 5.5 + i * .6} for i, w in enumerate(texts)]
    render.render_preview(src=VIDEO, info=INFO, start=5, end=15, title=title, words=says, fmt=fmt, captions=True, show_title=True,
                          out_path=out, workdir=Path(WORK), name=fmt, at=0.3)
    return cv2.imread(str(out)).astype(int)


a = frame("aurora", ["Cortisol", "and", "melatonin"])
row = a[int(a.shape[0] * .678):int(a.shape[0] * .705)]                       # through the caption
mid = row[:, int(a.shape[1] * .3):int(a.shape[1] * .7)].sum(axis=2)
ok("Aurora: white words on a dark box", np.median(mid) < 200 and mid.max() > 600, (int(np.median(mid)), int(mid.max())))
for says in (["Cortisol", "and", "melatonin"], ["WWWWWWWWW", "MMMMMMMMM", "WWWWWWW"], ["Donaudampfschifffahrtsgesellschaft"], ["go", "to", "it"]):
    c = frame("creator", says)
    h, w = c.shape[:2]
    band = c[int(h * .58):int(h * .68)]
    xs = np.where((band[:, :, 2] > 215) & (band[:, :, 1] > 180))[1]
    ok(f"Creator Pop keeps {' '.join(says)[:24]} away from the edges", xs.min() > w * .05 and xs.max() < w * .95, (round(xs.min() / w, 3), round(xs.max() / w, 3)))

print("== trailing video")
T = Path(WORK) / "t"
T.mkdir()


def movie(name, size="1080x1920", dur=2.0, sound=True, color="green", ext="mp4"):
    f = T / f"{name}.{ext}"
    run_ffmpeg(["-f", "lavfi", "-i", f"color=c={color}:s={size}:r=25:d={dur}", *(["-f", "lavfi", "-i", f"sine=f=880:d={dur}"] if sound else []),
                "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", *(["-c:a", "aac", "-shortest"] if sound else []), str(f)])
    return f


def send(f, name=None):
    with open(f, "rb") as h:
        return web.post("/api/trailing", files={"file": (name or Path(f).name, h, "video/mp4")})


def loudness(f, a, b):
    raw = T / "snd.raw"
    run_ffmpeg(["-ss", str(a), "-t", str(b - a), "-i", str(f), "-vn", "-ac", "1", "-ar", "8000", "-f", "s16le", str(raw)])
    return float(np.abs(np.frombuffer(raw.read_bytes(), np.int16).astype(float)).mean())


def pixel(f, at, x=540, y=960):
    cap = cv2.VideoCapture(str(f))
    cap.set(cv2.CAP_PROP_POS_MSEC, at * 1000)
    good, frame = cap.read()
    cap.release()
    return tuple(int(v) for v in frame[y, x]) if good else None


def clip(name, outro=True):
    out = T / f"{name}.mp4"
    render.render_clip(src=str(talk), info=TALK, start=1, end=4, title="A title", words=[], fmt="cinema", captions=False, show_title=True,
                       outro=outro, out_path=out, workdir=T, clip_id=name, enhance="standard")
    return out


green = lambda p: p is not None and p[1] > 90 and p[0] < 60 and p[2] < 60
trail_default = (config.ASSETS / "outro.mp4").read_bytes()
st = web.get("/api/config").json()["trailing"]
ok("starts with the default trailing video", not st["custom"] and st["available"] and abs(st["seconds"] - 2.0) < 0.1, st)
talk = T / "talk.mp4"                 # red picture without any sound: whatever is heard later comes from the trailing video
run_ffmpeg(["-f", "lavfi", "-i", "color=c=red:s=640x360:r=30:d=6", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(talk)])
TALK = probe(talk)
r = send(movie("own", dur=2.5))
ok("an own video is accepted", r.status_code == 200 and r.json()["custom"] and abs(r.json()["seconds"] - 2.5) < 0.1, r.text[:120])
c = clip("with")
ok("the clip is longer by the trailing video", abs(probe(c)["duration"] - 5.5) < 0.12, f"{probe(c)['duration']:.2f} s")
ok("the clip comes first, the trailing video after it", not green(pixel(c, 2.8)) and green(pixel(c, 3.2)) and green(pixel(c, 5.2)), [pixel(c, x) for x in (2.8, 3.2, 5.2)])
ok("the trailing video has its own sound, exactly from its start", loudness(c, 3.15, 5.3) > 500 and loudness(c, 0.2, 2.85) < 5, [round(loudness(c, 3.15, 5.3)), round(loudness(c, 0.2, 2.85))])
ok("switched off, nothing is added", abs(probe(clip("without", False))["duration"] - 3.0) < 0.1)
send(movie("silent", dur=1.0, sound=False))
c = clip("silent_end")
ok("a trailing video without sound works", abs(probe(c)["duration"] - 4.0) < 0.12 and probe(c)["has_audio"] and loudness(c, 3.1, 3.9) < 5)
send(movie("wide", size="1280x720", dur=1.0))
c = clip("wide_end")
p = probe(c)
ok("a wide video is centred, with dark bars", (p["width"], p["height"]) == (1080, 1920) and green(pixel(c, 3.5)) and max(pixel(c, 3.5, y=100)) < 60)
good = web.get("/api/config").json()["trailing"]["v"]
fake = T / "fake.mp4"
fake.write_bytes(b"not a video at all" * 100)
cut = T / "cut.mp4"
cut.write_bytes((T / "own.mp4").read_bytes()[:400])
for what, f, name in (("a text file", fake, "x.txt"), ("a fake video", fake, None), ("a broken video", cut, None),
                      ("a video of more than 60 seconds", movie("long", size="64x64", dur=63, sound=False), None),
                      ("a blink of a video", movie("blink", size="64x64", dur=0.2, sound=False), None)):
    r = send(f, name)
    ok(f"{what} is refused with a reason", r.status_code == 400 and len(r.json()["detail"]) > 20, r.json().get("detail"))
ok("a refused video leaves the old one in use", web.get("/api/config").json()["trailing"]["v"] == good)
ok("no half-finished videos are left", not [f.name for f in brand.DIR.iterdir() if ".upload" in f.name or f.suffix == ".tmp"])
ok("another website cannot change it", web.delete("/api/trailing", headers={"Origin": "https://evil.example"}).status_code == 403)
r = web.delete("/api/trailing").json()
ok("the default comes back untouched", not r["custom"] and web.get("/api/trailing.mp4").content == trail_default == (config.ASSETS / "outro.mp4").read_bytes())

print("== switching it per clip, and the test run")
jid = jobs.new_job_id()
jobs.job_dir(jid).mkdir(parents=True)
(jobs.job_dir(jid) / "words.json").write_text("[]")
saved_submit, saved_queue = jobs._executor.submit, jobs.queue_render
jobs._executor.submit = lambda *a, **k: None
jobs.queue_render = lambda *a, **k: None
opts = main._clean_options({"provider": "deepseek", "outro": True, "test_mode": True})
jobs.create_job(jid, "x.mp4", talk, {**TALK, "duration": 1800.0, "has_audio": True}, opts)
jobs._executor.submit = saved_submit


def three(j):
    j["clips"] = [jobs._new_clip(f"c{i}", "n", 0, 30, "cinema", "t") for i in (1, 2, 3)]
    j["clips"][2].pop("outro")          # a clip saved by an earlier version


jobs.mutate(jid, three)
on = lambda: [jobs.outro_on(jobs.get(jid), c) for c in jobs.get(jid)["clips"]]
ok("clips follow the project", on() == [True, True, True], on())
r = web.patch(f"/api/jobs/{jid}/clips/c2", json={"outro": False})
ok("one clip can be switched off", r.status_code == 200 and on() == [True, False, True], on())
web.patch(f"/api/jobs/{jid}/clips/c2", json={"title": "Other"})
ok("another edit leaves the switch alone", on() == [True, False, True])
jobs.restyle(jid, fmt=None, captions=None, show_title=None, outro=False)
web.patch(f"/api/jobs/{jid}/clips/c1", json={"outro": True})
ok("one clip can be switched on when the project has none", on() == [True, False, False], on())
jobs.restyle(jid, fmt=None, captions=None, show_title=None, outro=True)
ok("applying to all clips wins over single switches", on() == [True, True, True])
jobs.queue_render = saved_queue

asked = []
saved_extract = transcribe.extract_audio


def stop_here(src, dst, duration=None):
    asked.append(duration)
    raise RuntimeError("far enough")


transcribe.extract_audio = stop_here
(jobs.job_dir(jid) / "words.json").unlink()
try:
    jobs._run_pipeline(jid)
except Exception as exc:
    print("  ", type(exc).__name__, exc)
transcribe.extract_audio = saved_extract
ok("a test run listens to the first 5 minutes", asked == [300.0], asked)
e = lambda d: estimate.estimate(d, opts)["stages"]["transcribe"]["est"]
ok("the time estimate knows it too", e(300) == e(3600) and e(150) < e(300))

print("== local AI models")
ok("the page has at least 3 choices before Ollama answers", len(web.get("/api/config").json()["ollama_suggested"]) >= 3)
real_open = main.urllib.request.urlopen


def ollama(models):
    def fake(url, timeout=None):
        if models is None:
            raise OSError("not running")
        return io.BytesIO(json.dumps({"models": models}).encode())
    main.urllib.request.urlopen = fake


GEN = ["completion"]
ollama([{"name": "mine:latest", "size": 5e9, "capabilities": GEN}, {"name": "qwen3.5:4b", "size": 3.3e9, "capabilities": GEN},
        {"name": "embed:latest", "size": 1e8, "capabilities": ["embedding"]}, {"name": "old:1b", "size": 9e14}])
r = web.get("/api/ollama/models").json()
ok("installed models are listed, embedding models are not", r["models"] == ["mine:latest", "qwen3.5:4b", "old:1b"], r["models"])
ok("a suggestion that is installed is not listed twice", "qwen3.5:4b" not in [m["name"] for m in r["suggested"]] and len(r["suggested"]) >= 3)
ok("a model larger than the memory is marked", [m["fits"] for m in r["installed"]] == [True, True, False])
ollama(None)
r = web.get("/api/ollama/models").json()
ok("without Ollama there are still at least 3 choices", not r["running"] and len(r["suggested"]) >= 3, len(r["suggested"]))

saved = os.environ.pop("CHOPSCENE_MOCK_LLM", None)
start = lambda model: web.post("/api/jobs", data={"options": json.dumps({"provider": "ollama", "model": model})})
try:
    ollama([{"name": "mine:latest", "size": 5e9, "capabilities": GEN}])
    r = start("gpt-oss:20b")
    ok("a project with a missing model is stopped at once, with the command", r.status_code == 400 and "ollama pull gpt-oss:20b" in r.json()["detail"], r.json()["detail"])
    ok("an installed model goes on", "Choose a video" in start("mine:latest").json()["detail"] and "Choose a video" in start("mine").json()["detail"])
finally:
    if saved is not None:
        os.environ["CHOPSCENE_MOCK_LLM"] = saved
    main.urllib.request.urlopen = real_open

print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
sys.exit(1 if FAIL else 0)
