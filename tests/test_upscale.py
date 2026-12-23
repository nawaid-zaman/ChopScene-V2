"""AI upscaling with the real upscaler, on an isolated server. Passes with a note when the upscaler is not installed."""
import json, os, subprocess, sys, time, shutil
import numpy as np
import requests

from common import B, DATA, LOG, PATIENCE, ROOT, VIDEO, WORK, server_programs
from app import config
FF = config.find_binary("ffmpeg")
FP = config.find_binary("ffprobe")
PASS, FAIL = [], []


def ok(name, cond, extra=""):
    (PASS if cond else FAIL).append(name)
    print(("  PASS  " if cond else "  FAIL  ") + name + (f"  [{extra}]" if extra else ""), flush=True)


def get(path, **kw): return requests.get(B + path, timeout=300, **kw)
def post(path, body=None): return requests.post(B + path, json=body if body is not None else {}, timeout=600)
def patch(path, body): return requests.patch(B + path, json=body, timeout=60)
def job(jid): return get(f"/api/jobs/{jid}").json()
def clip(jid, cid): return next(c for c in job(jid)["clips"] if c["id"] == cid)


def wait(jid, cond, t=600, step=0.4):
    s = time.time()
    while time.time() - s < t * PATIENCE:
        j = job(jid)
        if cond(j): return j
        time.sleep(step)
    raise SystemExit(f"TIMEOUT ({jid}): {j['status']} {j['stage']} {j['message']}")


def wait_clip(jid, cid, t=600):
    s = time.time()
    while time.time() - s < t * PATIENCE:
        c = clip(jid, cid)
        if c["status"] in ("ready", "error"): return c
        time.sleep(0.5)
    raise SystemExit("clip timeout " + str(clip(jid, cid)))


def upload(path, **opt):
    o = {"provider": "deepseek", "format": "fullbleed", "clip_length": "short", "whisper_model": "tiny", "test_mode": True, **opt}
    with open(path, "rb") as f:
        r = requests.post(B + "/api/jobs", data={"options": json.dumps(o)}, files={"file": (os.path.basename(path), f, "video/mp4")}, timeout=120)
    r.raise_for_status()
    return r.json()["id"]


def vprobe(path):
    d = json.loads(subprocess.run([FP, "-v", "error", "-show_entries", "stream=codec_type,width,height,bit_rate:format=duration,bit_rate,size", "-of", "json", path], capture_output=True, text=True).stdout)
    v = next(s for s in d["streams"] if s["codec_type"] == "video")
    return int(v["width"]), int(v["height"]), float(d["format"]["duration"]), int(d["format"]["size"]), any(s["codec_type"] == "audio" for s in d["streams"])


def frame(path, t, w=270, h=480):
    raw = subprocess.run([FF, "-v", "error", "-ss", f"{t:.3f}", "-i", path, "-frames:v", "1", "-vf", f"scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(h, w, 3).astype(np.float32)


def procs(name):
    return server_programs(name)


excerpt = VIDEO      # 1280x720 excerpt of the test video, made by the Batch C tests
assert os.path.exists(excerpt), "excerpt missing"

if not get("/api/upscale").json()["installed"]:
    print("The AI upscaler is not installed, so there is nothing to test.\n0 passed, 0 failed")
    sys.exit(0)
print("== server and upscaler status")
cfg = get("/api/config").json()
ok("server up (mock AI)", cfg["mock"] is True)
st = get("/api/upscale").json()
ok("upscaler reported installed", st["installed"] is True and st["program"] is True, str({k: st[k] for k in ("installed", "model")}))
ok("nothing left to download", st["download"]["mb"] == 0, str(st["download"]))
ok("licence stated", st["licence"] == "AGPL-3.0")
ok("governor lists the upscale limit", get("/api/resources").json()["limits"].get("upscale") == 1)

print("== speed test")
t = time.time()
r = post("/api/upscale/test")
b = r.json().get("benchmark")
ok("speed test stores a result", r.status_code == 200 and b and b["sec_per_mpx"] > 0, f"{b} in {time.time()-t:.0f}s")

print("== a project to work on")
ja = upload(excerpt)
ja_j = wait(ja, lambda j: j["status"] in ("ready", "error"))
ok("project finished", ja_j["status"] == "ready", ja_j.get("error") or "")
ca = ja_j["clips"][0]

print("== plan endpoint")
cid = ca["id"]
p1 = get(f"/api/jobs/{ja}/clips/{cid}/upscale").json()
ok("720p source in a cropping design: useful", p1["useful"] and p1["factor"] > 2 and p1["installed"], str({k: p1[k] for k in ("factor", "scale", "seconds", "tested")}))
ok("plan has a time estimate after the speed test", p1["seconds"] and p1["seconds"] > 0)
p2 = get(f"/api/jobs/{ja}/clips/{cid}/upscale?fmt=cinema").json()
ok("a design that shrinks the picture: not useful, with a reason", p2["useful"] is False and p2.get("reason"), p2.get("reason", ""))
ok("unknown clip -> 404", get(f"/api/jobs/{ja}/clips/nope/upscale").status_code == 404)

print("== AI upscale of one short clip")
start = ca["start"]
r = patch(f"/api/jobs/{ja}/clips/{cid}", {"start": start, "end": start + 3.0, "ai_upscale": True})
ok("PATCH accepted", r.status_code == 200, r.text[:100])
t0 = time.time()
seen_msgs = set()
while time.time() - t0 < 900 * PATIENCE:
    c = clip(ja, cid)
    seen_msgs.add(c["message"])
    if c["status"] in ("ready", "error") and time.time() - t0 > 2: break
    time.sleep(0.5)
c = clip(ja, cid)
took1 = time.time() - t0
ok("clip ready after AI upscale", c["status"] == "ready" and not c.get("error"), f"{took1:.0f}s {c.get('error')} {c.get('ai_error')}")
ok("progress messages included AI upscaling", "AI upscaling" in seen_msgs, str(seen_msgs))
ok("clip remembers the enlargement", c.get("ai") and c["ai"]["width"] > 700 and not c.get("ai_error"), str(c.get("ai")))
cache = f"{DATA}/{ja}/clips/{cid}_up.mkv"
ok("cached enlarged video exists", os.path.exists(cache), f"{os.path.getsize(cache)/1e6:.1f} MB" if os.path.exists(cache) else "")
ok("no temporary folders left behind", not any(n.startswith("up_") for n in os.listdir(f"{DATA}/{ja}/clips")))
pa2 = f"{DATA}/{ja}/clips/{cid}.mp4"
w2, h2, d2, s2, a2 = vprobe(pa2)
ok("AI render is 1080x1920, 3 s, with sound", (w2, h2) == (1080, 1920) and abs(d2 - 3.0) < 0.35 and a2, f"{w2}x{h2} {d2:.2f}s audio={a2}")
# compare with a plain render of the same moment
ok_plain = patch(f"/api/jobs/{ja}/clips/{cid}", {"ai_upscale": False}).status_code == 200
wait_clip(ja, cid, 300)
ok("switching AI off removes the cached video", not os.path.exists(cache))
shutil.copy(pa2, WORK + "/ai_clip.mp4") if False else None
plain = f"{DATA}/{ja}/clips/{cid}.mp4"
shutil.copy(plain, WORK + "/plain_clip.mp4")
patch(f"/api/jobs/{ja}/clips/{cid}", {"ai_upscale": True})
time.sleep(1)
t0 = time.time(); wait_clip(ja, cid, 900); took2 = time.time() - t0
shutil.copy(f"{DATA}/{ja}/clips/{cid}.mp4", WORK + "/ai_clip.mp4")
fa = frame(WORK + "/ai_clip.mp4", 2.0); fp_ = frame(WORK + "/plain_clip.mp4", 2.0)
diff = float(np.abs(fa - fp_).mean())
ok("AI picture differs from the plain one but is the same scene", 0.3 < diff < 25, f"mean abs diff {diff:.2f}")

print("== reuse of the cached enlargement")
t0 = time.time()
patch(f"/api/jobs/{ja}/clips/{cid}", {"title": "A different title"})
time.sleep(1); c = wait_clip(ja, cid, 600); took3 = time.time() - t0
ok("a title change re-renders without redoing the AI", took3 < max(15.0, took2 * 0.4) and c["status"] == "ready", f"{took3:.0f}s vs {took2:.0f}s")

print("== design change keeps working with AI on")
patch(f"/api/jobs/{ja}/clips/{cid}", {"format": "creator"})
time.sleep(1); c = wait_clip(ja, cid, 900)
ok("creator design renders with AI", c["status"] == "ready" and not c.get("error"), c.get("ai_error") or "")
patch(f"/api/jobs/{ja}/clips/{cid}", {"format": "cinema"})
time.sleep(1); c = wait_clip(ja, cid, 900)
ok("a design that shrinks the picture renders normally and explains why", c["status"] == "ready" and c.get("ai_error"), c.get("ai_error") or "")
patch(f"/api/jobs/{ja}/clips/{cid}", {"format": "fullbleed", "ai_upscale": False})
wait_clip(ja, cid, 300)

print("== cancel while the AI is working")
c2 = ja_j["clips"][-1]["id"] if len(ja_j["clips"]) > 1 else cid
st2 = clip(ja, c2)["start"]
patch(f"/api/jobs/{ja}/clips/{c2}", {"start": st2, "end": st2 + 12.0, "ai_upscale": True})
t0 = time.time()
while time.time() - t0 < 60 * PATIENCE and clip(ja, c2)["message"] != "AI upscaling":
    time.sleep(0.3)
ok("reached the AI step", clip(ja, c2)["message"] == "AI upscaling")
time.sleep(6)
before = procs("upscayl-bin")
tc = time.time()
requests.post(B + f"/api/jobs/{ja}/clips/{c2}/cancel", timeout=30)
while time.time() - tc < 30 and clip(ja, c2)["status"] in ("queued", "rendering"):
    time.sleep(0.2)
tcancel = time.time() - tc
ok("clip cancel returns quickly", tcancel < 5, f"{tcancel:.1f}s, upscaler running before: {before}")
time.sleep(1.5)
ok("no upscaler or ffmpeg left running", procs("upscayl-bin") == 0, f"upscayl-bin={procs('upscayl-bin')}")
ok("no temporary folders left", not any(n.startswith("up_") for n in os.listdir(f"{DATA}/{ja}/clips")))
ok("clip not stuck rendering", clip(ja, c2)["status"] != "rendering", clip(ja, c2)["status"])

print("== fallback when the upscaler is missing")
models = str(ROOT) + "/bin/upscayl/models"
try:
    os.rename(models, models + "_x")
    time.sleep(0.2)
    pl = get(f"/api/jobs/{ja}/clips/{cid}/upscale").json()
    ok("plan reports not installed", pl["installed"] is False)
    patch(f"/api/jobs/{ja}/clips/{cid}", {"ai_upscale": True})
    time.sleep(1); c = wait_clip(ja, cid, 300)
    ok("clip still renders normally, with the reason kept", c["status"] == "ready" and c.get("ai_error"), c.get("ai_error") or "")
finally:
    if os.path.exists(models + "_x"):
        os.rename(models + "_x", models)
patch(f"/api/jobs/{ja}/clips/{cid}", {"ai_upscale": False})
wait_clip(ja, cid, 300)

print("== delete cleans the cache")
patch(f"/api/jobs/{ja}/clips/{cid}", {"ai_upscale": True})
time.sleep(1); wait_clip(ja, cid, 900)
ok("cache exists again", os.path.exists(f"{DATA}/{ja}/clips/{cid}_up.mkv"))
requests.delete(B + f"/api/jobs/{ja}/clips/{cid}", timeout=30)
ok("deleting the clip removes the cached video", not os.path.exists(f"{DATA}/{ja}/clips/{cid}_up.mkv"))

print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
for n in FAIL: print("  FAILED:", n)
sys.exit(1 if FAIL else 0)
