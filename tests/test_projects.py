"""End-to-end check of ChopScene v2 on an isolated server (mock AI, real Whisper/ffmpeg/yt-dlp)."""
import json, os, subprocess, sys, threading, time, http.server, socketserver, shutil
from pathlib import Path
import requests

from common import B, DATA, LOG, PATIENCE, ROOT, VIDEO, WORK, server_programs
from app import config
FF = config.find_binary("ffmpeg")
FP = config.find_binary("ffprobe")
PASS, FAIL = [], []


def ok(name, cond, extra=""):
    (PASS if cond else FAIL).append(name)
    print(("  PASS  " if cond else "  FAIL  ") + name + (f"  [{extra}]" if extra else ""))


def get(path): return requests.get(B + path, timeout=60)
def post(path, body=None): return requests.post(B + path, json=body if body is not None else {}, timeout=60)
def patch(path, body): return requests.patch(B + path, json=body, timeout=60)
def job(jid): return get(f"/api/jobs/{jid}").json()
def clips(jid): return {c["id"]: c for c in job(jid)["clips"]}


def wait(jid, cond, t=300, step=0.4):
    s = time.time()
    while time.time() - s < t * PATIENCE:
        j = job(jid)
        if cond(j): return j
        time.sleep(step)
    raise SystemExit(f"TIMEOUT waiting ({jid}): {j['status']} {j['stage']} {j['message']}")


def probe(path):
    out = subprocess.run([FP, "-v", "error", "-show_entries", "stream=codec_type,width,height:format=duration",
                          "-of", "json", path], capture_output=True, text=True).stdout
    d = json.loads(out)
    v = next(s for s in d["streams"] if s["codec_type"] == "video")
    return int(v["width"]), int(v["height"]), float(d["format"]["duration"]), any(s["codec_type"] == "audio" for s in d["streams"])


def ffprocs():
    return server_programs("ffmpeg")


def upload(path, **opt):
    o = {"provider": "deepseek", "format": "fullbleed", "clip_length": "short", "whisper_model": "small", **opt}
    with open(path, "rb") as f:
        r = requests.post(B + "/api/jobs", data={"options": json.dumps(o)}, files={"file": (os.path.basename(path), f, "video/mp4")}, timeout=120)
    r.raise_for_status()
    return r.json()["id"]


# ------------------------------------------------------------------ prepare
excerpt = VIDEO
if not os.path.exists(excerpt):
    subprocess.run([FF, "-y", "-v", "error", "-ss", "300", "-t", "150", "-i", VIDEO, "-vf", "scale=1280:-2", "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "26", "-c:a", "aac", excerpt], check=True)
print("excerpt:", probe(excerpt))
time.sleep(1)

# ------------------------------------------------------------------ 1. upload, then cancel while transcribing
print("\n1) upload a 150 s video, cancel while Whisper is transcribing")
jid = upload(excerpt)
j = wait(jid, lambda j: j["stage"] == "transcribe" and j["progress"] > 0.03, 120)
ok("upload accepted, transcription running", j["status"] == "running", f"progress {j['progress']:.2f}")
t = time.time()
r = post(f"/api/jobs/{jid}/cancel").json()
j = wait(jid, lambda j: j["status"] == "cancelled", 30)
dt = time.time() - t
ok("cancel during transcription stops quickly", dt < 10, f"{dt:.1f}s")
ok("no words.json left half-written", not os.path.exists(f"{DATA}/{jid}/words.json"))
ok("no leftover ffmpeg", ffprocs() == 0)

# ------------------------------------------------------------------ 2. resume -> full pipeline
print("\n2) resume: transcribe -> find moments -> titles -> render")
post(f"/api/jobs/{jid}/retry")
j = wait(jid, lambda j: j["status"] in ("ready", "error"), 600)
ok("pipeline finished", j["status"] == "ready", j.get("error") or "")
cl = j["clips"]
ok("clips were found", len(cl) >= 2, f"{len(cl)} clips")
ok("all clips ready", all(c["status"] == "ready" for c in cl))
ok("AI usage recorded", j.get("usage", {}).get("requests", 0) >= len(cl) + 1, str(j.get("usage")))
bad = []
for c in cl:
    p = f"{DATA}/{jid}/clips/{c['id']}.mp4"
    try:
        w, h, d, a = probe(p)
        if (w, h) != (1080, 1920) or not a or abs(d - (c["end"] - c["start"])) > 1.0: bad.append((c["id"], w, h, round(d, 1), a))
    except Exception as e:
        bad.append((c["id"], str(e)[:60]))
ok("every clip is 1080x1920 with audio and the right length", not bad, str(bad))
ok("thumbnails exist", all(os.path.exists(f"{DATA}/{jid}/clips/{c['id']}.jpg") for c in cl))
ok("all clips have no stale flag", not any(c.get("stale") for c in cl))
c1, c2 = cl[0]["id"], cl[1]["id"]

# ------------------------------------------------------------------ 3. previews
print("\n3) design previews")
import hashlib
def md5(b): return hashlib.md5(b).hexdigest()
imgs = {f["id"]: get(f"/api/jobs/{jid}/clips/{c1}/preview/{f['id']}.jpg") for f in get("/api/config").json()["formats"]}
ok("a preview of every design, all 200 JPEG", all(r.status_code == 200 and r.content[:2] == b"\xff\xd8" for r in imgs.values()))
ok("previews all differ per design", len({md5(r.content) for r in imgs.values()}) == len(imgs) >= 6)
p_on = get(f"/api/jobs/{jid}/clips/{c1}/preview/fullbleed.jpg?show_title=true&captions=true").content
p_nt = get(f"/api/jobs/{jid}/clips/{c1}/preview/fullbleed.jpg?show_title=false&captions=true").content
p_nc = get(f"/api/jobs/{jid}/clips/{c1}/preview/fullbleed.jpg?show_title=true&captions=false").content
ok("preview changes with title switch", md5(p_on) != md5(p_nt))
ok("preview changes with captions switch", md5(p_on) != md5(p_nc))
[os.utime(f, (1000, 1000)) for f in Path(f"{DATA}/{jid}/previews").glob("*.jpg")]
get(f"/api/jobs/{jid}/clips/{c1}/preview/cinema.jpg")
ok("a preview that is looked at again counts as used, the others do not", sum(f.stat().st_mtime > 2000 for f in Path(f"{DATA}/{jid}/previews").glob("*.jpg")) == 1)
ok("bad design -> 400", get(f"/api/jobs/{jid}/clips/{c1}/preview/nope.jpg").status_code == 400)
ok("unknown clip -> 404", get(f"/api/jobs/{jid}/clips/zz/preview/cinema.jpg").status_code == 404)
ok("too-short range -> 400", get(f"/api/jobs/{jid}/clips/{c1}/preview/cinema.jpg?start=10&end=11").status_code == 400)

# ------------------------------------------------------------------ 4. per-clip title / captions
print("\n4) per-clip title and captions switches")
v0 = clips(jid)[c1]["version"]
patch(f"/api/jobs/{jid}/clips/{c1}", {"show_title": False, "captions": False})
wait(jid, lambda j: {c["id"]: c for c in j["clips"]}[c1]["status"] == "ready" and {c["id"]: c for c in j["clips"]}[c1]["version"] > v0, 200)
c = clips(jid)[c1]
ok("clip stores its own switches", c["show_title"] is False and c["captions"] is False)
ok("other clips untouched (follow project)", clips(jid)[c2]["show_title"] is None and clips(jid)[c2]["captions"] is None)
patch(f"/api/jobs/{jid}/clips/{c1}", {"title": "Edited title"})
time.sleep(0.5)
c = clips(jid)[c1]
ok("editing only the title keeps the switches", c["show_title"] is False and c["captions"] is False)
wait(jid, lambda j: {c["id"]: c for c in j["clips"]}[c1]["status"] == "ready", 200)
patch(f"/api/jobs/{jid}/clips/{c1}", {"show_title": None, "captions": None})
wait(jid, lambda j: {c["id"]: c for c in j["clips"]}[c1]["status"] == "ready" and not {c["id"]: c for c in j["clips"]}[c1]["stale"], 200)
c = clips(jid)[c1]
ok("null puts a clip back to following the project", c["show_title"] is None and c["captions"] is None)

# ------------------------------------------------------------------ 5. design-for-all resets per-clip choices and cancel one clip
print("\n5) apply-to-all + per-clip cancel")
patch(f"/api/jobs/{jid}/clips/{c2}", {"captions": False})
wait(jid, lambda j: {c["id"]: c for c in j["clips"]}[c2]["status"] == "ready" and not {c["id"]: c for c in j["clips"]}[c2]["stale"], 200)
post(f"/api/jobs/{jid}/restyle", {"format": "cinema", "captions": True})
time.sleep(0.8)
cs = clips(jid)
ok("restyle sets the design on every clip", all(c["format"] == "cinema" for c in cs.values()))
ok("restyle resets the per-clip captions switch", all(c["captions"] is None for c in cs.values()))
wait(jid, lambda j: any(c["status"] == "rendering" and c["progress"] > 0.05 for c in j["clips"]), 60)
rendering = [c["id"] for c in job(jid)["clips"] if c["status"] == "rendering"][0]
queued = [c["id"] for c in job(jid)["clips"] if c["status"] == "queued"]
vb = clips(jid)[rendering]["version"]
t = time.time()
post(f"/api/jobs/{jid}/clips/{rendering}/cancel")
if queued: post(f"/api/jobs/{jid}/clips/{queued[0]}/cancel")
wait(jid, lambda j: {c["id"]: c for c in j["clips"]}[rendering]["status"] != "rendering", 20)
ok("per-clip cancel stops the running render fast", time.time() - t < 5, f"{time.time() - t:.1f}s")
cs = clips(jid)
ok("cancelled clip keeps old video, flagged stale", cs[rendering]["status"] == "ready" and cs[rendering]["stale"] and cs[rendering]["version"] == vb)
rest = [c for c in queued[1:]]
wait(jid, lambda j: not any(c["status"] in ("queued", "rendering") for c in j["clips"]), 300)
cs = clips(jid)
ok("the remaining clips still finished", all(not cs[x]["stale"] and cs[x]["status"] == "ready" for x in rest), str(rest))
ok("project still 'ready'", job(jid)["status"] == "ready")

# ------------------------------------------------------------------ 6. delete while running
print("\n6) delete a project while it is transcribing")
jid2 = upload(excerpt)
wait(jid2, lambda j: j["stage"] == "transcribe" and j["progress"] > 0.03, 120)
r = requests.delete(B + f"/api/jobs/{jid2}", timeout=30)
time.sleep(4)
ok("delete accepted", r.status_code == 200)
ok("project folder is gone", not os.path.exists(f"{DATA}/{jid2}"))
ok("project not listed", jid2 not in [x["id"] for x in get("/api/jobs").json()])
ok("no leftover ffmpeg", ffprocs() == 0)

# ------------------------------------------------------------------ 7. cancel an upload mid-way (server cleanup)
print("\n7) browser aborts an upload")
before = set(os.listdir(DATA))
def slow_body():
    with open(VIDEO, "rb") as f:
        for _ in range(6):
            yield f.read(1 << 20); time.sleep(0.2)
try:
    requests.post(B + "/api/jobs", data={"options": "{}"}, files={"file": ("x.mp4", slow_body(), "video/mp4")}, timeout=1.0)
except Exception:
    pass
time.sleep(3)
ok("aborted upload leaves no folder behind", set(os.listdir(DATA)) - before == set(), str(set(os.listdir(DATA)) - before))

# ------------------------------------------------------------------ 8. download cancel (throttled local server)
print("\n8) cancel a link download")
class H(http.server.BaseHTTPRequestHandler):
    def do_HEAD(self):
        self.send_response(200); self.send_header("Content-Type", "video/mp4"); self.send_header("Content-Length", str(os.path.getsize(VIDEO))); self.end_headers()
    def do_GET(self):
        size = os.path.getsize(VIDEO)
        self.send_response(200); self.send_header("Content-Type", "video/mp4"); self.send_header("Content-Length", str(size)); self.end_headers()
        try:
            with open(VIDEO, "rb") as f:
                while chunk := f.read(256 * 1024):
                    self.wfile.write(chunk); time.sleep(0.12)
        except Exception:
            pass
    def log_message(self, *a): pass
srv = socketserver.ThreadingTCPServer(("127.0.0.1", 8798), H); srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
r = requests.post(B + "/api/jobs", data={"options": json.dumps({"provider": "deepseek", "format": "fullbleed", "whisper_model": "small"}),
                                         "url": "http://127.0.0.1:8798/video.mp4", "title": "Local download", "duration": "1500"}, timeout=30)
if r.status_code != 200:
    ok("link job created", False, r.text[:200])
else:
    jid3 = r.json()["id"]
    j = wait(jid3, lambda j: j["stage"] == "download" and j["progress"] > 0.005 or j["status"] == "error", 60)
    ok("download is running", j["status"] == "running", f"{j['message']} {j['progress']:.3f} {j.get('error') or ''}")
    t = time.time(); post(f"/api/jobs/{jid3}/cancel")
    j = wait(jid3, lambda j: j["status"] == "cancelled", 30)
    ok("cancel during download stops quickly", time.time() - t < 10, f"{time.time() - t:.1f}s")
    time.sleep(1)
    left = os.listdir(f"{DATA}/{jid3}")
    print("      files left in project folder:", left)
    ok("no big partial file kept as a finished source", not any(x.startswith("source.") and not x.endswith(".part") for x in left), str(left))
    requests.delete(B + f"/api/jobs/{jid3}", timeout=30)
srv.shutdown()

print("\nRESULT: %d passed, %d failed" % (len(PASS), len(FAIL)))
for f in FAIL: print("  FAILED:", f)
sys.exit(1 if FAIL else 0)
