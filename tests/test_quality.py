"""Video quality: Better against Standard, on an isolated server with real rendering."""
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

print("== quality option: Better vs Standard")
ja = upload(excerpt)                         # default: better
jb = upload(excerpt, enhance="standard")
jc = upload(excerpt, enhance="bogus")
ok("default option is better", job(ja)["options"]["enhance"] == "better")
ok("standard is kept", job(jb)["options"]["enhance"] == "standard")
ok("unknown value falls back to better", job(jc)["options"]["enhance"] == "better")
for jid in (ja, jb):
    wait(jid, lambda j: j["status"] in ("ready", "error"), 600)
ja_j, jb_j = job(ja), job(jb)
ok("both pipelines finished", ja_j["status"] == "ready" and jb_j["status"] == "ready", f"{ja_j['status']} {jb_j['status']} {ja_j.get('error')} {jb_j.get('error')}")
ca, cb = ja_j["clips"][0], jb_j["clips"][0]
pa = f"{DATA}/{ja}/clips/{ca['id']}.mp4"; pb = f"{DATA}/{jb}/clips/{cb['id']}.mp4"
wa, ha, da, sa, aa = vprobe(pa); wb, hb, db, sb, ab = vprobe(pb)
ok("outputs are 1080x1920 with sound", (wa, ha, wb, hb) == (1080, 1920, 1080, 1920) and aa and ab)
ok("Better file is bigger than Standard (more bits kept)", (sa / da) > 1.2 * (sb / db), f"{sa/da*8/1e6:.1f} vs {sb/db*8/1e6:.1f} Mbit/s")
est_a = get("/api/estimate") if False else None
e1 = post("/api/estimate", {"duration": 600, "options": {"provider": "deepseek", "format": "fullbleed", "enhance": "better"}}).json()["stages"]["render"]["est"]
e2 = post("/api/estimate", {"duration": 600, "options": {"provider": "deepseek", "format": "fullbleed", "enhance": "standard"}}).json()["stages"]["render"]["est"]
ok("time estimate is higher for Better", e1 >= e2, f"{e1}s vs {e2}s (may be learned values)")

print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
for n in FAIL: print("  FAILED:", n)
sys.exit(1 if FAIL else 0)
