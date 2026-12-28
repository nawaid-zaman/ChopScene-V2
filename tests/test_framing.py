"""Batch C checks on an isolated server (mock AI, real Whisper / ffmpeg / face detectors)."""
import json, os, subprocess, sys, time, hashlib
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


def get(path, **kw): return requests.get(B + path, timeout=120, **kw)
def post(path, body=None): return requests.post(B + path, json=body if body is not None else {}, timeout=300)
def put(path, body): return requests.put(B + path, json=body, timeout=60)
def patch(path, body): return requests.patch(B + path, json=body, timeout=60)
def job(jid): return get(f"/api/jobs/{jid}").json()
def clips(jid): return {c["id"]: c for c in job(jid)["clips"]}


def wait(jid, cond, t=600, step=0.4):
    s = time.time()
    while time.time() - s < t * PATIENCE:
        j = job(jid)
        if cond(j): return j
        time.sleep(step)
    raise SystemExit(f"TIMEOUT ({jid}): {j['status']} {j['stage']} {j['message']}")


def wait_clip(jid, cid, t=300):
    return wait(jid, lambda j: next(c for c in j["clips"] if c["id"] == cid)["status"] in ("ready", "error"), t)


def upload(path, **opt):
    o = {"provider": "deepseek", "format": "fullbleed", "clip_length": "short", "whisper_model": "tiny", **opt}
    with open(path, "rb") as f:
        r = requests.post(B + "/api/jobs", data={"options": json.dumps(o)}, files={"file": (os.path.basename(path), f, "video/mp4")}, timeout=120)
    r.raise_for_status()
    return r.json()["id"]


def probe(path):
    d = json.loads(subprocess.run([FP, "-v", "error", "-show_entries", "stream=codec_type,width,height:format=duration", "-of", "json", path], capture_output=True, text=True).stdout)
    v = next(s for s in d["streams"] if s["codec_type"] == "video")
    return int(v["width"]), int(v["height"]), float(d["format"]["duration"])


def frame(path, t, w, h):
    raw = subprocess.run([FF, "-v", "error", "-ss", f"{t:.3f}", "-i", path, "-frames:v", "1", "-vf", f"scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(h, w, 3).astype(np.float32)


def ffprocs():
    return server_programs("ffmpeg")


excerpt = VIDEO
if not os.path.exists(excerpt):
    subprocess.run([FF, "-y", "-v", "error", "-ss", "300", "-t", "150", "-i", VIDEO, "-vf", "scale=1280:-2", "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "26", "-c:a", "aac", excerpt], check=True)
print("excerpt:", probe(excerpt))

# ------------------------------------------------------------------ 1. pipeline follows the speaker by default
print("\n1) pipeline: follow the speaker is on by default")
cfg = get("/api/config").json()
ok("config reports trackers and cropping designs", "trackers" in cfg and {"signature", "fullbleed", "creator", "highlighter"} <= set(cfg["cropping"]) and "aurora" not in cfg["cropping"], str(cfg["trackers"]))
ok("both detectors available", all(v is None for v in cfg["trackers"].values()), str(cfg["trackers"]))
t0 = time.time()
jid = upload(excerpt)
j = wait(jid, lambda j: j["status"] in ("ready", "error"), 900)
ok("pipeline finished", j["status"] == "ready", j.get("error") or f"{time.time()-t0:.0f}s")
cl = j["clips"]
ok("clips found", len(cl) >= 2, f"{len(cl)}")
ok("project option follow is on", j["options"].get("follow") is True)
auto = [c for c in cl if c.get("crop") and c["crop"]["mode"] == "auto"]
ok("every clip was analysed (mode auto)", len(auto) == len(cl), str([c.get("crop", {}) and c["crop"].get("mode") for c in cl]))
ok("every clip has at least a start key", all(c["crop"]["keys"] for c in cl), str([len(c["crop"]["keys"]) for c in cl]))
ok("keys lie inside the clip range", all(c["start"] - 0.01 <= k["t"] <= c["end"] + 0.01 for c in cl for k in c["crop"]["keys"]))
ok("analysis range recorded", all(c["crop"]["range"] == [c["start"], c["end"]] for c in cl))
ok("no clip is stale or errored", all(c["status"] == "ready" and not c.get("stale") for c in cl))
bad = [(c["id"], probe(f"{DATA}/{jid}/clips/{c['id']}.mp4")[:2]) for c in cl if probe(f"{DATA}/{jid}/clips/{c['id']}.mp4")[:2] != (1080, 1920)]
ok("all clips 1080x1920", not bad, str(bad))
c1 = cl[0]["id"]
clip1 = clips(jid)[c1]

# ------------------------------------------------------------------ 2. frame + analyse endpoints
print("\n2) frame and analyse endpoints")
r = get(f"/api/jobs/{jid}/frame.jpg?t=10&w=640")
ok("frame.jpg returns a JPEG", r.status_code == 200 and r.content[:2] == b"\xff\xd8", f"{len(r.content)} bytes")
ok("frame beyond the end is clamped, not an error", get(f"/api/jobs/{jid}/frame.jpg?t=99999").status_code == 200)
ok("frame for unknown project -> 404", get("/api/jobs/nope/frame.jpg?t=1").status_code == 404)
for eng in ("yunet", "mediapipe"):
    t = time.time()
    r = post(f"/api/jobs/{jid}/clips/{c1}/crop/analyse", {"engine": eng})
    d = r.json() if r.status_code == 200 else {}
    ok(f"analyse with {eng} works", r.status_code == 200 and d.get("keys") and d.get("samples") and d["engine"] == eng,
       f"{time.time()-t:.1f}s keys={len(d.get('keys', []))} cuts={len(d.get('cuts', []))} stats={d.get('stats')}")
ok("analyse with an unknown engine -> 400", post(f"/api/jobs/{jid}/clips/{c1}/crop/analyse", {"engine": "bogus"}).status_code == 400)
ok("analyse with a bad range -> 400", post(f"/api/jobs/{jid}/clips/{c1}/crop/analyse", {"start": 5, "end": 6}).status_code == 400)
ok("analyse for unknown clip -> 404", post(f"/api/jobs/{jid}/clips/zz/crop/analyse", {}).status_code == 404)
r = post(f"/api/jobs/{jid}/clips/{c1}/crop/analyse", {"start": clip1["start"], "end": clip1["start"] + 20})
ok("analyse an unsaved trim", r.status_code == 200 and all(k["t"] <= clip1["start"] + 20.01 for k in r.json()["keys"]))
ok("analyse changed nothing on the clip", clips(jid)[c1]["crop"] == clip1["crop"])

# ------------------------------------------------------------------ 3. set the framing by hand and check the rendered pixels
print("\n3) manual framing is rendered exactly where the keys say")
s0 = clip1["start"]
keys = [{"t": s0, "x": 0.2, "g": 0}, {"t": s0 + 4, "x": 0.8, "g": 0}]
r = put(f"/api/jobs/{jid}/clips/{c1}/crop", {"mode": "manual", "keys": keys})
ok("PUT crop manual accepted", r.status_code == 200, r.text[:100])
wait_clip(jid, c1)
cc = clips(jid)[c1]
ok("clip re-rendered with manual framing", cc["status"] == "ready" and cc["crop"]["mode"] == "manual" and len(cc["crop"]["keys"]) == 2 and cc["version"] > clip1["version"])
out = f"{DATA}/{jid}/clips/{c1}.mp4"
sw, sh, _ = probe(excerpt)
H = 480; SW = round(sw * H / sh)
def expect(c):
    left = min(max(c * SW - 135, 0), SW - 270)
    return left
def diff(t_out, t_src, left):
    o = frame(out, t_out, 270, 480)
    s = frame(excerpt, t_src, SW, H)
    l = int(round(left))
    return float(np.abs(o - s[:, l:l + 270]).mean())
t_a, t_b = 1.5, 6.0
src_a, src_b = s0 + t_a, s0 + t_b
for name, (t_out, t_src, c_ok, c_bad) in {"before the jump (x=0.2)": (t_a, src_a, 0.2, 0.8), "after the jump (x=0.8)": (t_b, src_b, 0.8, 0.2)}.items():
    d_ok, d_bad, d_mid = diff(t_out, t_src, expect(c_ok)), diff(t_out, t_src, expect(c_bad)), diff(t_out, t_src, expect(0.5))
    ok(f"frame {name} matches the expected crop", d_ok < 0.6 * min(d_bad, d_mid), f"expected {d_ok:.1f}  other {d_bad:.1f}  centre {d_mid:.1f}")

# the jump happens at exactly s0+4: a frame just before and just after
d_before = diff(3.9, s0 + 3.9, expect(0.2)); d_after = diff(4.1, s0 + 4.1, expect(0.8))
ok("jump lands on the right frames", d_before < 12 and d_after < 12, f"before {d_before:.1f} after {d_after:.1f}")

# smooth glide: halfway through, the window is between the two positions
r = put(f"/api/jobs/{jid}/clips/{c1}/crop", {"mode": "manual", "keys": [{"t": s0, "x": 0.2, "g": 0}, {"t": s0 + 3, "x": 0.8, "g": 2.0}]})
wait_clip(jid, c1)
d_mid_pos = diff(4.0, s0 + 4.0, expect(0.5)); d_start = diff(4.0, s0 + 4.0, expect(0.2)); d_end = diff(4.0, s0 + 4.0, expect(0.8))
ok("smooth glide is halfway at the middle of the glide", d_mid_pos < min(d_start, d_end), f"mid {d_mid_pos:.1f} start {d_start:.1f} end {d_end:.1f}")

# ------------------------------------------------------------------ 4. validation
print("\n4) validation")
ok("unknown mode -> 400", put(f"/api/jobs/{jid}/clips/{c1}/crop", {"mode": "sideways", "keys": []}).status_code == 400)
ok("manual without points -> 400", put(f"/api/jobs/{jid}/clips/{c1}/crop", {"mode": "manual", "keys": []}).status_code == 400)
ok("x outside 0..1 -> 400", put(f"/api/jobs/{jid}/clips/{c1}/crop", {"mode": "manual", "keys": [{"t": s0, "x": 2.0, "g": 0}]}).status_code == 400)
ok("time outside the video -> 400", put(f"/api/jobs/{jid}/clips/{c1}/crop", {"mode": "manual", "keys": [{"t": 99999, "x": 0.5, "g": 0}]}).status_code == 400)
ok("glide too long -> 400", put(f"/api/jobs/{jid}/clips/{c1}/crop", {"mode": "manual", "keys": [{"t": s0, "x": 0.5, "g": 50}]}).status_code == 400)
ok("garbage key -> 400", put(f"/api/jobs/{jid}/clips/{c1}/crop", {"mode": "manual", "keys": [{"nope": 1}]}).status_code == 400)
ok("unknown clip -> 404", put(f"/api/jobs/{jid}/clips/zz/crop", {"mode": "center", "keys": []}).status_code == 404)
ok("a refused change left the clip alone", clips(jid)[c1]["crop"]["mode"] == "manual")

# ------------------------------------------------------------------ 5. centre, auto, and framing saved with other edits
print("\n5) centre / auto / saved together with other edits")
put(f"/api/jobs/{jid}/clips/{c1}/crop", {"mode": "center", "keys": []})
wait_clip(jid, c1)
cc = clips(jid)[c1]
ok("centre mode keeps no keys", cc["crop"]["mode"] == "center" and cc["crop"]["keys"] == [])
d_c = diff(1.5, src_a, expect(0.5)); d_l = diff(1.5, src_a, expect(0.2))
ok("centre render is the middle of the picture", d_c < 0.5 * d_l, f"centre {d_c:.1f} left {d_l:.1f}")
put(f"/api/jobs/{jid}/clips/{c1}/crop", {"mode": "auto", "keys": []})
wait_clip(jid, c1)
cc = clips(jid)[c1]
ok("auto with no keys finds the speaker at render time", cc["crop"]["mode"] == "auto" and len(cc["crop"]["keys"]) >= 1 and cc["status"] == "ready", f"{len(cc['crop']['keys'])} keys")
r = patch(f"/api/jobs/{jid}/clips/{c1}", {"title": "Framed together", "crop": {"mode": "manual", "keys": [{"t": s0, "x": 0.3, "g": 0}]}})
ok("PATCH accepts a crop", r.status_code == 200)
wait_clip(jid, c1)
cc = clips(jid)[c1]
ok("title and framing saved by one PATCH", cc["title"] == "Framed together" and cc["crop"]["mode"] == "manual" and cc["crop"]["keys"][0]["x"] == 0.3)
ok("PATCH with a bad crop -> 400", patch(f"/api/jobs/{jid}/clips/{c1}", {"crop": {"mode": "manual", "keys": []}}).status_code == 400)

# trimming a clip that follows the speaker analyses again
c2 = cl[1]["id"]
before = clips(jid)[c2]["crop"]
patch(f"/api/jobs/{jid}/clips/{c2}", {"start": clips(jid)[c2]["start"] + 1.0})
wait_clip(jid, c2)
after = clips(jid)[c2]["crop"]
ok("trimming re-analyses an automatic clip", after["range"] != before["range"] and after["range"][0] == round(clips(jid)[c2]["start"], 2), f"{before['range']} -> {after['range']}")

# a design that does not crop never needs the speaker
patch(f"/api/jobs/{jid}/clips/{c2}", {"format": "blurframe"})
wait_clip(jid, c2)
ok("blur frame renders without trouble", clips(jid)[c2]["status"] == "ready")

# ------------------------------------------------------------------ 6. previews follow the framing
print("\n6) design previews use the framing")
put(f"/api/jobs/{jid}/clips/{c1}/crop", {"mode": "manual", "keys": [{"t": s0, "x": 0.2, "g": 0}, {"t": s0 + 4, "x": 0.8, "g": 0}]})
wait_clip(jid, c1)
p1 = get(f"/api/jobs/{jid}/clips/{c1}/preview/fullbleed.jpg?at=1").content
p2 = get(f"/api/jobs/{jid}/clips/{c1}/preview/fullbleed.jpg?at=6").content
ok("preview at two moments shows two framings", hashlib.md5(p1).hexdigest() != hashlib.md5(p2).hexdigest())
pb1 = get(f"/api/jobs/{jid}/clips/{c1}/preview/blurframe.jpg?at=1").content
pb2 = get(f"/api/jobs/{jid}/clips/{c1}/preview/blurframe.jpg?at=6").content
ok("a design that does not crop still previews", pb1[:2] == b"\xff\xd8" and pb2[:2] == b"\xff\xd8")

# ------------------------------------------------------------------ 7. cancel while finding the speaker
print("\n7) cancel while the speaker is being looked for")
st = clips(jid)[c1]["start"]
patch(f"/api/jobs/{jid}/clips/{c1}", {"crop": {"mode": "auto", "keys": []}})
j = wait(jid, lambda j: next(c for c in j["clips"] if c["id"] == c1)["message"] == "Finding the speaker", 60, 0.1)
t = time.time()
post(f"/api/jobs/{jid}/clips/{c1}/cancel")
wait(jid, lambda j: next(c for c in j["clips"] if c["id"] == c1)["status"] != "rendering", 30, 0.1)
dt = time.time() - t
ok("cancelling during the search stops quickly", dt < 5, f"{dt:.1f}s")
time.sleep(1)
ok("no ffmpeg left behind", ffprocs() == 0, str(ffprocs()))
cc = clips(jid)[c1]
ok("clip is back to a sane state", cc["status"] in ("ready", "error") and not cc["message"], f"{cc['status']} {cc['error']}")
post(f"/api/jobs/{jid}/clips/{c1}/cancel")
r = patch(f"/api/jobs/{jid}/clips/{c1}", {"title": "after cancel"})
wait_clip(jid, c1)
ok("clip renders fine after a cancelled search", clips(jid)[c1]["status"] == "ready")

# ------------------------------------------------------------------ 8. project with follow off
print("\n8) follow the speaker switched off for a project")
jid2 = upload(excerpt, follow=False, test_mode=True)
j2 = wait(jid2, lambda j: j["status"] in ("ready", "error"), 900)
ok("project finished", j2["status"] == "ready", j2.get("error") or "")
ok("no analysis was made", all(c.get("crop") is None for c in j2["clips"]), str([c.get("crop") for c in j2["clips"]]))
cid = j2["clips"][0]["id"]
r = post(f"/api/jobs/{jid2}/clips/{cid}/crop/analyse", {})
ok("the editor can still find the speaker on request", r.status_code == 200 and r.json()["keys"])
ok("and that changed nothing", clips(jid2)[cid].get("crop") is None)

print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
for f in FAIL: print("  FAILED:", f)
sys.exit(1 if FAIL else 0)
