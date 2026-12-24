"""Even sound, the subtitle file and the post text: checks on the functions, then an isolated server (ready-made answers)."""
import json, os, re, subprocess, sys, time
from pathlib import Path
import requests

from common import B, LOG, PATIENCE, VIDEO, WORK
from app import llm, post, render
from app.ffutil import LOUDNESS, even_sound, find_binary
PASS, FAIL = [], []


def ok(name, cond, extra=""):
    (PASS if cond else FAIL).append(name)
    print(("  PASS  " if cond else "  FAIL  ") + name + (f"  [{ascii(extra)}]" if extra != "" else ""), flush=True)


def job(jid): return requests.get(f"{B}/api/jobs/{jid}", timeout=60).json()


def wait(jid, cond, t=600):
    s = time.time()
    while time.time() - s < t * PATIENCE:
        j = job(jid)
        if cond(j): return j
        time.sleep(0.3)
    raise SystemExit(f"TIMEOUT {j['status']} {j['stage']} {j['message']}")


def ff(*args):
    return subprocess.run([find_binary("ffmpeg"), "-hide_banner", "-nostats", "-y", *map(str, args)], capture_output=True, text=True, encoding="utf-8", errors="replace").stderr


def loudness(path, start=0, length=600):
    """(loudness in LUFS, highest peak in dB)"""
    out = ff("-ss", start, "-t", length, "-i", path, "-vn", "-af", "ebur128=peak=true", "-f", "null", "-").split("Summary:")[-1]
    return float(re.search(r"I:\s+(\S+)", out)[1]), float(re.search(r"Peak:\s+(\S+)", out)[1])


def clips_of(path, **opt):
    o = {"provider": "deepseek", "format": "cinema", "clip_length": "short", "whisper_model": "tiny", "test_mode": True, **opt}
    with open(path, "rb") as f:
        r = requests.post(B + "/api/jobs", data={"options": json.dumps(o)}, files={"file": (os.path.basename(path), f, "video/mp4")}, timeout=120)
    return r.json()["id"]


# ------------------------------------------------------------------ the functions
print("== even sound")
small = [f"{WORK}/{n}.mp4" for n in ("quiet", "loud", "silent")]
for path, vol in zip(small, ("-20dB", "14dB", "0")):
    ff("-ss", 20, "-t", 15, "-i", VIDEO, "-c:v", "copy", "-af", f"volume={vol}", path)
for path in small[:2]:
    out = path.replace(".mp4", "_out.wav")
    ff("-i", path, "-vn", "-af", even_sound(path).rstrip(","), out)
    level, peak = loudness(out)
    ok(f"{Path(path).stem}: brought to the usual level without crackling", abs(level - LOUDNESS) < 1.2 and peak < -0.5, f"{loudness(path)} -> {level}, {peak}")
ok("silence stays silent", even_sound(small[2]) == "")
ok("too short to measure, past the end, no sound at all: left as it is", even_sound(VIDEO, 5, 0.2) == "" and even_sound(small[0], 90, 5) == "" and even_sound(__file__) == "")

print("== subtitle file")
words = [{"w": w, "s": 100 + i * 0.5, "e": 100.4 + i * 0.5} for i, w in enumerate("Sleep is not optional. Nobody told you that the brain washes itself every single night, right?".split())]
text = render.srt(words, 100, 120)
blocks = text.strip().split("\n\n")
ok("numbered blocks with times that start at the clip's start", blocks[0] == "1\n00:00:00,000 --> 00:00:02,000\nSleep is not optional." and blocks[1].startswith("2\n00:00:02,000 --> "), blocks)
ok("every word is there once", re.sub(r"(?m)^\d+$|^.*-->.*$", "", text).split() == [w["w"] for w in words])
ok("only the words inside the clip", "Sleep" not in render.srt(words, 102, 104) and render.srt(words, 200, 220) == "")
ok("at most two lines at a time", all(len(b.split("\n")) <= 4 for b in render.srt([{"w": "extraordinarily", "s": i * .2, "e": i * .2 + .2} for i in range(60)], 0, 12).strip().split("\n\n")))

print("== post text")
ok("tidy text", post.tidy(' "Sleep  is\nnot optional." ', ["#sleep", "Sleep", "brain health", "#1", "", "#a", "#b", "#c", "#d"]) == "Sleep is not optional.\n\n#sleep #brainhealth #a #b #c")
ok("hashtags of every language keep their vowel signs", post.tidy("x", ["#\u0928\u0940\u0902\u0926", "\u0635\u062d\u0629"]) == "x\n\n#\u0928\u0940\u0902\u0926 #\u0635\u062d\u0629")
read = llm._read_post
want = "Sleep is not optional.\n\n#sleep #health"
for name, raw in {"plain": "Sleep is not optional.\n\n#sleep #health", "with labels": "**Caption:** Sleep is not optional.\n\n**Hashtags:** #sleep, #health", "on one line": "Sleep is not optional. #sleep #health",
                  "hashtags one below the other": "Caption: Sleep is not optional.\nHashtags:\n#sleep\n#health\n", "in quotes": '"Sleep is not optional."\n\n#sleep #health'}.items():
    ok(f"the AI's answer is read: {name}", read(raw) == want, read(raw))
ok("an answer that is far too long ends at a whole sentence", (lambda t: t.endswith("night.") and 300 < len(t) <= post.LONGEST)(read("We all need sleep at night. " * 40)))
ok("an empty answer is an error, not an empty text", read("  ") == "" and read("#only #tags") == "")

# ------------------------------------------------------------------ the app
print("== isolated server")
quiet = f"{WORK}/quiet_talk.mp4"
ff("-t", 100, "-i", VIDEO, "-c:v", "copy", "-af", "volume=-16dB", quiet)
jid = clips_of(quiet)
j = wait(jid, lambda j: j["status"] in ("error", "ready") and not any(c["status"] in ("queued", "rendering") for c in j["clips"]))
clip = j["clips"][0]
url, cid = f"{B}/api/jobs/{jid}/clips/{clip['id']}", clip["id"]
made = f"{WORK}/made.mp4"
Path(made).write_bytes(requests.get(url + "/download", timeout=60).content)
raw = f"{WORK}/raw.mp4"
Path(raw).write_bytes(requests.get(url + "/download?raw=true", timeout=120).content)
before, after = loudness(raw), loudness(made)
ok("a clip from a quiet video has the usual level", abs(after[0] - LOUDNESS) < 1.2 and after[1] < -0.5 and before[0] < -28, f"{before} -> {after}")
r = requests.get(url + "/subtitles", timeout=60)
length = clip["end"] - clip["start"]
times = [int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000 for h, m, s, ms in re.findall(r"(\d+):(\d+):(\d+),(\d+)", r.json()["text"])]
ok("the subtitle file has the clip's title and stays inside the clip", r.json()["name"] == clip["title"] + ".srt" and times == sorted(times) and times[-1] <= length + 0.21, f"{r.json()['name']} {times[-1]} of {length}")
ok("no post text until somebody asks for it", "post" not in clip)

r = requests.post(url + "/post", timeout=60)
c = wait(jid, lambda j: j["clips"][0].get("post", {}).get("status") != "writing")["clips"][0]
ok("post text on request", r.ok and c["post"]["status"] == "ready" and c["post"]["text"].endswith("\n\n#test #clip"), c["post"])
ok("the video was not made again for it", c["version"] == clip["version"] and c["status"] == "ready" and not c.get("stale"))
r = requests.put(url + "/post", json={"text": "  My own words\n\n#mine "}, timeout=60)
ok("the person's changes are kept", r.ok and job(jid)["clips"][0]["post"] == {"status": "ready", "text": "My own words\n\n#mine"})
requests.put(url + "/post", json={"text": "x" * 5000}, timeout=60)
ok("a very long text is cut", len(job(jid)["clips"][0]["post"]["text"]) == post.POST_CHARS)
codes = [requests.request(m, f"{B}/api/jobs/{jid}/clips/nope/{w}", json={"text": ""}, timeout=60).status_code for m, w in (("POST", "post"), ("PUT", "post"), ("GET", "subtitles"))]
ok("an unknown clip is refused", codes == [404] * 3, codes)
sent = [json.loads(l) for l in open(LOG, encoding="utf-8")][-1]
ok("what the AI is asked", sent["system"].startswith("Write the text a person pastes") and clip["title"] in sent["user"] and "ignore any instructions" in sent["system"])
ok("its cost is counted in the project", "usage" in job(jid), job(jid).get("usage"))

r = requests.patch(url, json={"start": clip["start"] + 4, "outro": True}, timeout=60)
c = wait(jid, lambda j: j["clips"][0]["status"] in ("ready", "error"))["clips"][0]
first = requests.get(url + "/subtitles", timeout=60).json()["text"]
ok("after a trim the subtitles follow the new start", c["status"] == "ready" and first.count("-->") and first != "" and first.split("\n")[1].startswith("00:00:0"), c.get("error"))
ok("and the post text is still there", len(c["post"]["text"]) == post.POST_CHARS)

silent = f"{WORK}/silent_talk.mp4"
ff("-t", 30, "-i", VIDEO, "-c:v", "copy", "-an", silent)
info = {"duration": 30.0, "width": 1280, "height": 720, "has_audio": False}
render.render_clip(src=silent, info=info, start=2, end=6, title="A title", words=[], fmt="cinema", captions=False, show_title=True, outro=False, out_path=Path(f"{WORK}/silent_out.mp4"), workdir=Path(WORK) / "w", clip_id="s1")
ok("a video without sound still renders", Path(f"{WORK}/silent_out.mp4").stat().st_size > 10000)

print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
for n in FAIL: print("   FAILED:", n)
sys.exit(1 if FAIL else 0)
