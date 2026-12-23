"""Batch E (video type) checks: unit checks on the prompt builders, then an isolated server (mock AI)."""
import json, os, sys, time
import requests

from common import B, DATA, LOG, PATIENCE, ROOT, VIDEO, WORK, server_programs
from app import llm
PASS, FAIL = [], []


def ok(name, cond, extra=""):
    (PASS if cond else FAIL).append(name)
    print(("  PASS  " if cond else "  FAIL  ") + name + (f"  [{extra}]" if extra else ""), flush=True)


def get(path): return requests.get(B + path, timeout=60)
def post(path, body=None): return requests.post(B + path, json=body if body is not None else {}, timeout=120)
def job(jid): return get(f"/api/jobs/{jid}").json()


def wait(jid, cond, t=900, step=0.5):
    s = time.time()
    while time.time() - s < t * PATIENCE:
        j = job(jid)
        if cond(j): return j
        time.sleep(step)
    raise SystemExit(f"TIMEOUT {j['status']} {j['stage']} {j['message']}")


def upload(path, **opt):
    o = {"provider": "deepseek", "format": "cinema", "clip_length": "short", "whisper_model": "tiny", "test_mode": True, **opt}
    with open(path, "rb") as f:
        r = requests.post(B + "/api/jobs", data={"options": json.dumps(o)}, files={"file": (os.path.basename(path), f, "video/mp4")}, timeout=120)
    return r


def log_lines():
    if not os.path.exists(LOG): return []
    return [json.loads(l) for l in open(LOG, encoding="utf-8") if l.strip()]


# ------------------------------------------------------------------ unit checks
print("== prompt builders")
OLD_TITLE_START = "You write titles for short vertical videos."
ok("no type, no note: pick context is empty (prompt unchanged)", llm.pick_context("other", "") == "")
ok("no type, no note: title prompt is exactly the base prompt", llm.title_system("other", "") == llm.TITLE_PROMPT)
base = llm.WORK_PROMPT.format(min_s=20, max_s=60, context="")
ok("default clip-picking prompt ends with the marker and has no 'About this video'",
   base.rstrip().endswith("Transcript starts below:") and "About this video" not in base)
ok("seven types in the list, 'other' first",
   [t["id"] for t in llm.VIDEO_TYPES] == ["other", "podcast", "lecture", "tutorial", "story", "panel", "speech"])
for t in llm.VIDEO_TYPES[1:]:
    ctx = llm.pick_context(t["id"], "")
    ok(f"{t['id']}: pick block added, sits before the subtitles marker",
       ctx.startswith("About this video: ") and ctx.endswith("\n\n") and t["pick"] in ctx
       and llm.WORK_PROMPT.format(min_s=20, max_s=60, context=ctx).rstrip().endswith("Transcript starts below:"))
    ts = llm.title_system(t["id"], "")
    ok(f"{t['id']}: title prompt extended, still starts the same way",
       ts.startswith(llm.TITLE_PROMPT) and t["title"] in ts and ts.startswith(OLD_TITLE_START))
ok("unknown type behaves like 'other'", llm.pick_context("nonsense", "") == "" and llm.title_system("nonsense", "") == llm.TITLE_PROMPT)
ok("note alone (type 'other') is added to both prompts",
   'added this note about the video: "chef talks street food"' in llm.pick_context("other", "chef talks street food")
   and "chef talks street food" in llm.title_system("other", "chef talks street food"))
ok("type + note are combined", all(x in llm.pick_context("podcast", "chef") for x in (llm.VIDEO_TYPES[1]["pick"], '"chef"')))
long = "x" * 500
ok("note is cut to 300 characters", len(llm.clean_note(long)) == 300)
ok("note: line breaks and control characters become single spaces", llm.clean_note("a\n\nb\t\x00c   d") == "a b c d")
ok("note: None / numbers are safe", llm.clean_note(None) == "" and llm.clean_note(42) == "42")
weird = "braces {x} {} {0} and %s"
try:
    out = llm.WORK_PROMPT.format(min_s=20, max_s=60, context=llm.pick_context("podcast", weird))
    ok("note containing { } does not break the prompt", weird in out)
except Exception as e:
    ok("note containing { } does not break the prompt", False, repr(e))

print("== what the AI functions really send (monkeypatched complete)")
seen = []
real_complete = llm.complete
llm.complete = lambda provider, system, user, model=None, effort=None, usage=None: (seen.append((system, user)) or ("A Short Title" if system.startswith("You write titles") else "| T | 00:00:00.000 | 00:00:40.000 | 00:40 |"))
chunks = [{"s": i * 2.0, "e": i * 2.0 + 2.0, "text": f"line {i}"} for i in range(30)]
llm.find_segments("chatgpt", chunks, 80.0, 20, 60, 450, 10, video_type="podcast", note="chef")
sys_, usr = seen[-1]
ok("find_segments: system prompt unchanged", sys_ == llm.SYSTEM_PROMPT)
ok("find_segments: user prompt has the podcast hint and the note before the subtitles",
   "About this video:" in usr and "podcast or interview" in usr and '"chef"' in usr
   and usr.index("About this video") < usr.index("Transcript starts below") < usr.index("line 0"))
seen.clear()
llm.find_segments("chatgpt", chunks, 80.0, 20, 60, 450, 10)
ok("find_segments with defaults: identical to the old prompt", seen[-1][1] == llm.WORK_PROMPT.format(min_s=20, max_s=60, context="") + "\n\n" + "\n\n".join(llm.srt_entries(chunks)))
seen.clear()
llm.make_title("chatgpt", "some words said here", "Fallback", None, None, "lecture", "physics")
ok("make_title: system prompt carries type and note", "lecture" in seen[-1][0] and '"physics"' in seen[-1][0] and seen[-1][0].startswith(llm.TITLE_PROMPT))
seen.clear()
llm.make_title("chatgpt", "some words said here", "Fallback")
ok("make_title with defaults: identical to the old prompt", seen[-1][0] == llm.TITLE_PROMPT)
llm.complete = real_complete

print("== rewritten prompts (Batch E #6)")
ok("picking prompt has no Duration column and tells the AI to copy timestamps",
   "Duration" not in llm.WORK_PROMPT and "copy them exactly" in llm.WORK_PROMPT and "| Segment Title | Start Time | End Time |" in llm.WORK_PROMPT)
ok("picking prompt keeps the clip length placeholders", "{min_s}" in llm.WORK_PROMPT and "{max_s}" in llm.WORK_PROMPT and "{context}" in llm.WORK_PROMPT)
ok("hook rule is softened (no 'first 3 seconds', no 'Start without a hook')", "3 seconds" not in llm.WORK_PROMPT and "without a hook" not in llm.WORK_PROMPT)
ok("title prompt asks for Title Case, same language, no clickbait", all(x in llm.TITLE_PROMPT for x in ("Title Case", "same language", "clickbait")))
three = "| Segment Title | Start Time | End Time |\n|---|---|---|\n| A Clip | 00:01:02.500 | 00:01:50.000 |\n| B Clip | 00:03:00.000 | 00:03:45.250 |"
four = "| Segment Title | Start Time | End Time | Duration |\n|---|---|---|---|\n| A Clip | 00:01:02.500 | 00:01:50.000 | 00:48 |"
r3, r4 = llm.parse_table(three), llm.parse_table(four)
ok("3-column table parses", len(r3) == 2 and r3[0]["start"] == 62.5 and r3[1]["end"] == 225.25, str(r3))
ok("old 4-column replies still parse", len(r4) == 1 and r4[0]["end"] == 110.0)
ok("empty table (header only) gives no clips", llm.parse_table("| Segment Title | Start Time | End Time |\n|---|---|---|") == [])
ok("mock recognises the new title prompt", llm._mock(llm.TITLE_PROMPT, "hello there big world of video").startswith("Hello There"))

print("== reviewer fixes")
ok("picking prompt skips outros", "outros (thanks for watching" in llm.WORK_PROMPT)
ok("picking prompt forbids back-to-back splits of one explanation", "back-to-back clips" in llm.WORK_PROMPT)
ok("picking prompt has the hard length rule with both limits", "at least {min_s} and at most {max_s} seconds" in llm.WORK_PROMPT)
ok("edge rule is limited to section boundaries", "cut off by the section boundary" in llm.WORK_PROMPT and "real first and last lines are fine" in llm.WORK_PROMPT)
ok("title prompt: Title Case only where the language uses it", "Title Case if the language normally capitalises words" in llm.TITLE_PROMPT)
rendered = llm.WORK_PROMPT.format(min_s=30, max_s=120, context="")
ok("length rule renders with the real numbers", "at least 30 and at most 120 seconds" in rendered)
_real = llm.complete
calls = []
def fake(replies):
    it = iter(replies)
    def f(provider, system, user, model=None, effort=None, usage=None):
        calls.append(system)
        return next(it)
    return f
llm.complete = fake(["Short Title Here"])
calls.clear(); t = llm.make_title("chatgpt", "words words", "Fallback")
ok("title within 8 words: one request only", t == "Short Title Here" and len(calls) == 1)
llm.complete = fake(["How To Become The Most Powerful Person In Any Room", "Become The Most Powerful Person"])
calls.clear(); t = llm.make_title("chatgpt", "words words", "Fallback")
ok("10-word title: asked once more and the shorter title is used", t == "Become The Most Powerful Person" and len(calls) == 2 and "10 words" in calls[1], t)
llm.complete = fake(["One Two Three Four Five Six Seven Eight Nine Ten", "One Two Three Four Five Six Seven Eight Nine"])
calls.clear(); t = llm.make_title("chatgpt", "words words", "Fallback")
ok("still too long after the retry: cut to 8 words", t == "One Two Three Four Five Six Seven Eight" and len(calls) == 2, t)
llm.complete = fake(["One Two Three Four Five Six Seven Eight Nine Ten", "A much longer retry that is not shorter at all really no"])
calls.clear(); t = llm.make_title("chatgpt", "words words", "Fallback")
ok("a longer retry is ignored, original cut to 8 words", t == "One Two Three Four Five Six Seven Eight", t)
llm.complete = fake([""])
calls.clear(); t = llm.make_title("chatgpt", "words words", "My Fallback Name")
ok("empty answer gives the fallback without a retry", t == "My Fallback Name" and len(calls) == 1)
llm.complete = _real

# ------------------------------------------------------------------ server checks
print("== isolated server")
cfg = get("/api/config").json()
ok("config lists the seven video types with labels and descriptions",
   len(cfg["video_types"]) == 7 and all(t["label"] and t["about"] for t in cfg["video_types"]) and cfg["note_max"] == 300, str([t["id"] for t in cfg["video_types"]]))
ok("config does not leak the long prompt text", all("pick" not in t and "title" not in t for t in cfg["video_types"]))

clip = VIDEO
if os.path.exists(LOG): os.remove(LOG)
r = upload(clip, video_type="podcast", video_note="y" * 500)
ok("project accepted with a type and an over-long note", r.status_code == 200, r.text[:100])
jid = r.json()["id"]
o = job(jid)["options"]
ok("stored: type is podcast, note cut to 300", o["video_type"] == "podcast" and len(o["video_note"]) == 300, f"{o['video_type']} {len(o['video_note'])}")
r2 = upload(clip, video_type="not-a-type", video_note=None)
j2 = r2.json()["id"]
o2 = job(j2)["options"]
ok("bogus type becomes 'other', missing note becomes empty", o2["video_type"] == "other" and o2["video_note"] == "", str(o2["video_type"]))
r3 = upload(clip)
j3 = r3.json()["id"]
ok("option left out entirely defaults to 'other'", job(j3)["options"]["video_type"] == "other")

j = wait(jid, lambda j: j["status"] in ("done", "error", "ready", "cancelled") or all(c["status"] in ("ready", "error") for c in j["clips"]) and j["clips"] and j["status"] != "running")
ok("podcast project finished without error", j["status"] != "error" and j["clips"] and j["clips"][0]["status"] == "ready", f"{j['status']} {j['message']}")
lines = log_lines()
picks = [l for l in lines if l["system"] == llm.SYSTEM_PROMPT]
titles = [l for l in lines if l["system"].startswith(OLD_TITLE_START)]
ok("the server's picking request carried the podcast hint", any("podcast or interview" in l["user"] for l in picks), f"{len(picks)} picking requests")
ok("the server's title request carried the podcast hint", any("podcast or interview" in l["system"] for l in titles), f"{len(titles)} title requests")
ok("the note was not stored with 500 characters in the prompts", all(("y" * 301) not in l["user"] and ("y" * 301) not in l["system"] for l in lines))

if os.path.exists(LOG): os.remove(LOG)
wait(j3, lambda j: j["clips"] and all(c["status"] in ("ready", "error") for c in j["clips"]))
lines = log_lines()
ok("a project with no type sends no extra paragraph", lines and all("About this video" not in l["user"] and l["system"] in (llm.SYSTEM_PROMPT, llm.TITLE_PROMPT) for l in lines), f"{len(lines)} requests")

# retitle uses the project's type too
if os.path.exists(LOG): os.remove(LOG)
cid = job(jid)["clips"][0]["id"]
rr = post(f"/api/jobs/{jid}/clips/{cid}/retitle")
ok("retitle accepted", rr.status_code < 300, rr.text[:100])
wait(jid, lambda j: j["clips"][0]["status"] == "ready" and not j["clips"][0].get("stale"), t=300)
ok("retitle request carried the podcast hint", any("podcast or interview" in l["system"] for l in log_lines()))

# a project made before this batch (no video_type in its options) still retitles
print("== old project without the new options")
old_id = None
for d in sorted(os.listdir(WORK + "/data/jobs")):
    try:
        jj = json.load(open(WORK + f"/data/jobs/{d}/job.json", encoding="utf-8"))
    except Exception:
        continue
    if "video_type" not in jj.get("options", {}) and any(c["status"] == "ready" for c in jj.get("clips", [])) and jj.get("source", {}).get("path", True):
        old_id = d
        break
ok("found a project from before this batch", old_id is not None)
if old_id:
    oj = job(old_id)
    oc = next(c for c in oj["clips"] if c["status"] == "ready")
    if os.path.exists(LOG): os.remove(LOG)
    rr = post(f"/api/jobs/{old_id}/clips/{oc['id']}/retitle")
    ok("old project: retitle accepted", rr.status_code < 300, rr.text[:100])
    wait(old_id, lambda j: next(c for c in j["clips"] if c["id"] == oc["id"])["status"] in ("ready", "error"), t=300)
    after = next(c for c in job(old_id)["clips"] if c["id"] == oc["id"])
    ok("old project: retitle finished and the prompt had no extra paragraph",
       after["status"] == "ready" and any(l["system"] == llm.TITLE_PROMPT for l in log_lines()), after["status"] + " " + str(after.get("error", ""))[:80])

print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
for n in FAIL: print("   FAILED:", n)
sys.exit(1 if FAIL else 0)
