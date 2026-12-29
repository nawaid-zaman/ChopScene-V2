"""The problems found in the December 2026 code review: each one is provoked here, so it cannot come back unnoticed.
Runs inside one process with a stand-in AI and a stand-in renderer, so nothing is really rendered."""
import json
import os
import shutil
import sys
import threading
import time
import traceback
from pathlib import Path

from common import VIDEO, WORK

import logging

from app import cancel, config, jobs, llm, main, render, resources, transcribe, upscale
from app.ffutil import FFmpegError, probe

logging.disable(logging.CRITICAL)
assert str(config.DATA).startswith(str(Path(WORK))), config.DATA
llm.RETRY_WAIT = (0.05, 0.05)
resources.SETTLE_SECONDS = 0.1             # nothing real is rendered here, so there is no load to wait for
PASS, FAIL = [], []
INFO = probe(VIDEO)
GB = resources.GB
OPT = {"provider": "deepseek", "model": "deepseek-v4-pro", "effort": "high", "format": "cinema", "clip_length": "standard", "whisper_model": "tiny",
       "language": "en", "captions": True, "show_title": True, "follow": False, "enhance": "standard", "video_type": "other", "video_note": "",
       "outro": False, "test_mode": False}


def ok(name, cond, extra=""):
    (PASS if cond else FAIL).append(name)
    print(("  PASS  " if cond else "  FAIL  ") + name + (f"  [{ascii(extra)}]" if extra != "" else ""), flush=True)


def section(name):
    def deco(fn):
        print(f"\n== {name}", flush=True)
        try:
            fn()
        except Exception:
            traceback.print_exc()
            FAIL.append(name + " (crashed)")
            print("  FAIL  crashed", flush=True)
        finally:
            llm.complete = real_complete
    return deco


def words(n): return [{"w": f"word{i}" + ("." if i % 9 == 8 else ""), "s": round(i * .4, 3), "e": round(i * .4 + .35, 3)} for i in range(n)]


def project(n_words=370, duration=None, **opt):
    jid = jobs.new_job_id()
    d = jobs.job_dir(jid)
    d.mkdir(parents=True)
    shutil.copy(VIDEO, d / "source.mp4")
    (d / "words.json").write_text(json.dumps(words(n_words)))
    jobs.create_job(jid, "x.mp4", d / "source.mp4", {**INFO, **({"duration": duration} if duration else {})}, {**OPT, **opt})
    return jid


def until(f, t=40):
    end = time.time() + t
    while time.time() < end:
        try:
            if f():
                return True
        except KeyError:
            pass
        time.sleep(.03)
    return False


def finished(j): return until(lambda: jobs.get(j)["status"] in ("ready", "error", "cancelled") and not any(c["status"] in ("queued", "rendering") for c in jobs.get(j)["clips"]))
def titles(j): return [c["title"] for c in jobs.get(j)["clips"]]


rendered = []


def fake_render(**k):
    rendered.append(k)
    for i in range(12):
        cancel.check()
        time.sleep(.04)
        k["on_progress"](i / 12)
    Path(k["out_path"]).write_bytes(b"x")


real_complete = llm.complete
render.render_clip = fake_render
render.make_thumb = lambda *a, **k: None


@section("deleting while something is being made")
def _():
    j = project()
    until(lambda: any(c["status"] == "rendering" and c["progress"] > 0 for c in jobs.get(j)["clips"]))
    cid = next(c["id"] for c in jobs.get(j)["clips"] if c["status"] == "rendering")
    jobs.delete_clip(j, cid)
    finished(j)
    x = jobs.get(j)
    ok("the project carries on when a clip is deleted during its render", x["status"] == "ready" and x["error"] is None, x["error"] or "")
    ok("the other clips are finished", len(x["clips"]) == 2 and all(c["status"] == "ready" for c in x["clips"]))
    ok("nothing of the deleted clip is left on disk", not list((jobs.job_dir(j) / "clips").glob(cid + "*")))
    j = project()
    until(lambda: any(c["status"] == "rendering" for c in jobs.get(j)["clips"]))
    with open(jobs.job_dir(j) / "source.mp4", "rb"):       # Windows keeps an open file: the first clean-up cannot remove it
        jobs.delete_job(j)
    ok("a project deleted during its render leaves no folder behind", until(lambda: not jobs.job_dir(j).exists(), 10))


@section("titles that fail")
def _():
    n = [0]

    def flaky(p, system, *a, **k):
        if system.startswith("You write titles"):
            n[0] += 1
            if n[0] <= 2:
                raise llm.LLMError("429 busy")
        return real_complete(p, system, *a, **k)
    llm.complete = flaky
    j = project()
    finished(j)
    ok("a title request that fails once is simply tried again", jobs.get(j)["status"] == "ready" and not any(t.startswith("Mock") for t in titles(j)), titles(j))

    def down(p, system, *a, **k):
        if system.startswith("You write titles"):
            raise llm.LLMError("429 busy")
        return real_complete(p, system, *a, **k)
    llm.complete = down
    j = project()
    finished(j)
    x = jobs.get(j)
    ok("no titles at all: the clips are still made", x["status"] == "ready" and all(c["version"] == 1 for c in x["clips"]), x["error"] or "")
    ok("and the missing titles are remembered, with the reason", all(c["title_pending"] for c in x["clips"]) and "429" in x["ai_note"])
    llm.complete = real_complete
    jobs.retry(j)
    until(lambda: not jobs.unfinished_ai(jobs.get(j)))
    finished(j)
    x = jobs.get(j)
    ok("asking again writes them and renews the videos", not any(t.startswith("Mock") for t in titles(j)) and all(c["version"] == 2 for c in x["clips"]) and x["ai_note"] is None, titles(j))

    def broke(p, system, *a, **k):
        if system.startswith("You write titles"):
            e = llm.LLMError("402 no balance")
            e.fatal = True
            raise e
        return real_complete(p, system, *a, **k)
    llm.complete = broke
    j = project()
    finished(j)
    ok("no balance stops a new project before anything is rendered", jobs.get(j)["status"] == "error" and "402" in jobs.get(j)["error"])
    llm.complete = real_complete
    jobs.retry(j)
    until(lambda: jobs.get(j)["status"] == "ready")
    ok("Retry then writes the titles", not any(t.startswith("Mock") for t in titles(j)), titles(j))

    def slow(p, system, *a, **k):
        if system.startswith("You write titles"):
            for _ in range(20):
                cancel.check()
                time.sleep(.05)
        return real_complete(p, system, *a, **k)
    llm.complete = slow
    j = project()
    until(lambda: jobs.get(j)["stage"] == "titles")
    jobs.cancel_job(j)
    until(lambda: jobs.get(j)["status"] == "cancelled")
    llm.complete = real_complete
    jobs.retry(j)
    until(lambda: jobs.get(j)["status"] == "ready")
    ok("Cancel during the titles, then Resume: the titles are written", not any(t.startswith("Mock") for t in titles(j)), titles(j))


@section("title wording")
def _():
    c = lambda t: llm._clean_title(t, "fallback name")
    ok("a curly apostrophe stays", c("Don\u2019t Trust Your Routine") == "Don\u2019t Trust Your Routine")
    hindi, arabic = "\u0928\u0940\u0902\u0926 \u0915\u093e \u0930\u093e\u091c\u093c", "\u0633\u0631 \u0627\u0644\u0646\u0648\u0645"
    ok("Hindi and Arabic titles stay", c(hindi).split()[0] == hindi.split()[0] and c(arabic) == arabic)
    ok("emoji and quotes go", c("\U0001f468\u200d\U0001f469 \u201cFamily\u201d \u2764\ufe0f Time \U0001f44d\U0001f3fd.") == "Family Time")
    ok("only emoji: the fallback is used", c("\U0001f600") == "fallback name")
    s = llm._shorten
    ok("shortening never leaves a sentence hanging", s("How To Become The Most Powerful Person In Any Room") == "How To Become The Most Powerful Person")
    ok("a natural break is preferred", s("Why Sleep Matters: The Hidden Cost Of Working Late At Night") == "Why Sleep Matters")
    n = [0]

    def f(*a, **k):
        n[0] += 1
        if n[0] == 1:
            return "One Two Three Four Five Six Seven Eight Nine"
        raise llm.LLMError("timeout")
    llm.complete = f
    ok("if asking for a shorter title fails, the first one is kept", llm.make_title("chatgpt", "hello", "fb") == "One Two Three Four Five Six Seven Eight")


@section("a part of the video the AI could not read")
def _():
    def half(p, system, user, *a, **k):
        if system == llm.SYSTEM_PROMPT and "\n1\n00:00:00" not in user:
            raise llm.LLMError("timeout")
        return real_complete(p, system, user, *a, **k)
    llm.complete = half
    j = project(4500, duration=1800.0, clip_length="short")
    until(lambda: jobs.get(j)["clips"], 60)
    finished(j)
    x = jobs.get(j)
    last = max(c["end"] for c in x["clips"])
    ok("the clips from the readable part are made", x["status"] == "ready" and last < 1000, f"last clip ends at {last}")
    ok("the missing sections are recorded (30 minutes = 3 sections, 2 failed)", [s["block"] for s in x["skipped"]] == [1, 2] and x["skipped"][-1]["end"] > 1700, x["skipped"])
    before = {c["id"] for c in x["clips"]}
    jobs.retry(j)                                   # still down
    until(lambda: jobs.get(j)["status"] == "ready" and jobs.get(j)["ai_note"])
    x = jobs.get(j)
    ok("asking again while the AI is still down changes nothing", x["status"] == "ready" and {c["id"] for c in x["clips"]} == before and x["skipped"])
    asked = []
    llm.complete = lambda p, system, user, *a, **k: (asked.append(system), real_complete(p, system, user, *a, **k))[1]
    jobs.retry(j)
    until(lambda: not jobs.unfinished_ai(jobs.get(j)), 60)
    x = jobs.get(j)
    ok("asking again reads only the two missing sections and adds their clips", asked.count(llm.SYSTEM_PROMPT) == 2 and max(c["end"] for c in x["clips"]) > 1700 and x["skipped"] == [],
       f"{asked.count(llm.SYSTEM_PROMPT)} requests, {len(before)} -> {len(x['clips'])} clips")
    ok("no clip was added twice", not any(llm._overlap(a, b) > .5 for i, a in enumerate(x["clips"]) for b in x["clips"][i + 1:]))
    jobs.cancel_job(j)
    n = [0]

    def chatty(*a, **k):
        n[0] += 1
        return "Sorry, I cannot help with that." if n[0] == 1 else "| Segment Title | Start Time | End Time |\n|---|---|---|"
    llm.complete = chatty
    r = llm.find_segments("chatgpt", [{"s": 0, "e": 2, "text": "hi"}], 60, 20, 60, 450, 10)
    ok("an answer without a table is asked again; an empty table means no clips", n[0] == 2 and r == [])


@section("AI upscaling")
def _():
    j = project()
    finished(j)
    c = jobs.get(j)["clips"][0]["id"]
    saved = upscale.plan, upscale.upscale_region, resources.governor.free_ram
    ran = []

    def clip(): return next(x for x in jobs.get(j)["clips"] if x["id"] == c)

    def render_ai():
        jobs.edit_clip(j, c, ai_upscale=True)
        until(lambda: clip()["status"] in ("ready", "error"))
        return clip()

    def fine(**k):
        ran.append(resources.governor.status()["active"])
        Path(k["out_path"]).write_bytes(b"v")
        return {"width": 100, "height": 100, "fps": 30.0}

    def boom(**k): raise FFmpegError("No space left on device")
    try:
        upscale.plan = lambda *a, **k: {"installed": True, "useful": True, "region": {"kind": "full", "w": 1280, "h": 720, "factor": 1.5}, "scale": 2, "model": "fast", "seconds": 5}
        resources.governor.free_ram = lambda: 8 * GB
        upscale.upscale_region = boom
        x = render_ai()
        ok("a full disk during AI upscaling does not fail the clip", x["status"] == "ready" and "No space" in x["ai_error"] and rendered[-1]["enlarged"] is None, x["error"] or "")
        upscale.upscale_region = fine
        x = render_ai()
        ok("with enough memory the AI picture is used", x["status"] == "ready" and x["ai_error"] is None and rendered[-1]["enlarged"])
        ok("no render permit is held while the AI works", ran[-1] == {"render": 0, "whisper": 0, "llm": 0, "upscale": 1}, ran[-1])
        resources.governor.free_ram = lambda: int(3.25 * GB)
        n = len(ran)
        t = time.time()
        jobs.edit_clip(j, c, start=clip()["start"] + 1)
        until(lambda: clip()["status"] in ("ready", "error"))
        x = clip()
        ok("below 4 GB: the normal picture is used and the reason is given", x["status"] == "ready" and len(ran) == n and "3.2 GB" in x["ai_error"] and "4 GB" in x["ai_error"], f"{time.time() - t:.0f} s: {x['ai_error']}")
        p = jobs.ai_plan(j, c)
        ok("the switch is told that memory is short", p["memory_ok"] is False and p["ram_free_gb"] == 3.2 and p["ram_need_gb"] == 4.0)
        resources.governor.free_ram = lambda: 4 * GB
        ok("exactly 4 GB is enough", jobs.ai_plan(j, c)["memory_ok"] is True)
    finally:
        upscale.plan, upscale.upscale_region, resources.governor.free_ram = saved
    g = resources.Governor()
    free = [3 * GB]
    g.free_ram = lambda: free[0]
    g._active["render"] = 1
    threading.Timer(1.0, lambda: free.__setitem__(0, 5 * GB)).start()
    ok("it waits for memory that our own renders will give back", g.wait_for_ram(4 * GB, grace=0.2) is True)
    free[0], g._active["render"] = 3 * GB, 0
    t = time.time()
    ok("it does not wait for other programs", g.wait_for_ram(4 * GB, grace=1.0) is False and time.time() - t < 3)


@section("captions after Re-subtitle and a longer trim")
def _():
    j = project()
    finished(j)
    c = jobs.get(j)["clips"][0]
    own = [{**w, "w": "NEW" + w["w"]} for w in words(370) if c["start"] <= (w["s"] + w["e"]) / 2 <= c["end"]]
    for rng in ([c["start"], c["end"]], None):              # None: a project from before the range was stored
        clip = {**c, "custom_words": own, "custom_range": rng, "end": c["end"] + 20}
        rel = render.rel_words(jobs._clip_words(j, clip), clip["start"], clip["end"])
        ok("the added part has captions" + ("" if rng else " (older project)"), rel[-1]["e"] > clip["end"] - clip["start"] - 1.0, f"{rel[-1]['e']:.0f} of {clip['end'] - clip['start']:.0f} s")
        ok("the re-subtitled part keeps the new words, none twice", rel[0]["w"].startswith("NEW") and not rel[-1]["w"].startswith("NEW") and len({w["s"] for w in rel}) == len(rel)
           and len({w["w"].replace("NEW", "") for w in rel}) == len(rel))
    ok("a clip where nothing was heard stays without captions", jobs._clip_words(j, {**c, "custom_words": [], "custom_range": [c["start"], c["end"]]}) == [w for w in words(370) if not c["start"] <= (w["s"] + w["e"]) / 2 <= c["end"]])


@section("who may use the server")
def _():
    from fastapi.testclient import TestClient
    web = TestClient(main.app, base_url="http://localhost:8765", raise_server_exceptions=False)
    ok("its own page works", web.get("/").status_code == 200 and web.get("/api/config").status_code == 200 and web.get("/static/app.js").status_code == 200)
    own = {"Origin": "http://localhost:8765", "Sec-Fetch-Site": "same-origin"}
    ok("its own requests work", web.post("/api/estimate", json={"duration": 60}, headers=own).status_code == 200)
    ok("127.0.0.1 works too", web.get("/api/config", headers={"Host": "127.0.0.1:8765"}).status_code == 200)
    ok("a request from another website is refused", web.post("/api/jobs/x/retry", headers={"Origin": "https://evil.example"}).status_code == 403)
    ok("also from another program's page on this computer", web.post("/api/jobs/x/retry", headers={"Origin": "http://localhost:3000"}).status_code == 403)
    ok("also without a named origin", web.post("/api/jobs/x/retry", headers={"Origin": "null"}).status_code == 403)
    ok("another site cannot load data either", web.get("/api/jobs", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403)
    ok("a foreign address that points here is refused", web.get("/api/jobs", headers={"Host": "evil.example"}).status_code == 403)
    ok("opening the app from a link still works", web.get("/", headers={"Sec-Fetch-Site": "cross-site"}).status_code == 200)
    saved, config.save_env = config.save_env, lambda v: ok("nothing with a line break reaches .env", False)
    try:
        ok("a key with a line break is refused", web.post("/api/settings", json={"ollama_model": 'x"\nEVIL=1'}).status_code == 400)
    finally:
        config.save_env = saved


@section("videos that cannot be used are refused in plain words")
def _():
    from fastapi.testclient import TestClient
    from app.ffutil import NO_SOUND, UNREADABLE, run_ffmpeg
    web = TestClient(main.app, base_url="http://localhost:8765", raise_server_exceptions=False)
    silent = Path(WORK) / "silent.mp4"
    run_ffmpeg(["-f", "lavfi", "-i", "color=c=green:s=320x180:r=25:d=3", "-c:v", "libx264", "-pix_fmt", "yuv420p", str(silent)])
    before = len(jobs.list_jobs())
    for what, data in {"a damaged video": Path(VIDEO).read_bytes()[:300000], "an empty file": b""}.items():
        r = web.post("/api/jobs", files={"file": ("x.mp4", data, "video/mp4")})
        ok(f"{what} is refused without technical words", r.status_code == 400 and r.json()["detail"] == UNREADABLE, r.text[:90])
    r = web.post("/api/jobs", files={"file": ("silent.mp4", silent.read_bytes(), "video/mp4")})
    ok("a video without sound is refused at once", r.status_code == 400 and r.json()["detail"] == NO_SOUND, r.text[:90])
    ok("and leaves no project behind", len(jobs.list_jobs()) == before)
    j = jobs.new_job_id()
    jobs.job_dir(j).mkdir(parents=True)
    shutil.copy(silent, jobs.job_dir(j) / "source.mp4")
    jobs.create_job(j, "x.mp4", jobs.job_dir(j) / "source.mp4", probe(silent), OPT)
    until(lambda: jobs.get(j)["status"] == "error")
    ok("a link without sound stops with the same words", jobs.get(j)["error"] == NO_SOUND, jobs.get(j)["error"])


@section("a test run counts one clip, resumed clips wait")
def _():
    from app import estimate
    ok("a test run is estimated with one clip", estimate.estimate(2700, {**OPT, "test_mode": True})["clips"] == 1 and estimate.estimate(2700, OPT)["clips"] > 5)
    j = project()
    finished(j)
    jobs.mutate(j, lambda x: (x.update(status="cancelled"), [c.update(status="error", error="Cancelled", version=0) for c in x["clips"]]))
    saved, jobs._submit = jobs._submit, lambda *a, **k: None          # look before anything runs
    try:
        jobs.retry(j)
    finally:
        jobs._submit = saved
    ok("after Resume the clips wait and are not called cancelled", {(c["status"], c["error"]) for c in jobs.get(j)["clips"]} == {("queued", None)})
    jobs._submit(j, jobs._run_pipeline, j)
    ok("and they are finished", until(lambda: jobs.get(j)["status"] == "ready" and all(c["status"] == "ready" for c in jobs.get(j)["clips"])) is not False)


@section("downloads are checked, memory is given back")
def _():
    f = Path(WORK) / "model.bin"
    f.write_bytes(b"not the model")
    try:
        upscale._verify(f, "upscayl-lite-4x.bin")
        ok("a changed file is refused", False)
    except upscale.UpscaleError:
        ok("a changed file is refused and removed", not f.exists())
    real = [p for p in upscale.MODELS_DIR.glob("upscayl-lite-4x.*") if p.name in upscale.SHA256]
    for p in real:
        shutil.copy(p, f)
        upscale._verify(f, p.name)
    ok("the genuine model files are accepted", f.exists() or not real, f"{len(real)} checked")
    saved = resources.governor.free_ram
    try:
        transcribe._models["x"] = object()
        resources.governor.free_ram = lambda: resources.governor.snap.ram_total
        transcribe.release_if_tight()
        kept = bool(transcribe._models)
        resources.governor.free_ram = lambda: 2 * GB
        transcribe.release_if_tight()
        ok("the speech model stays loaded with plenty of memory and is released when it is short", kept and not transcribe._models)
    finally:
        resources.governor.free_ram = saved


# ------------------------------------------------------------------ previews
print("\npreviews: the store")
store = Path(WORK) / "previews_store"
store.mkdir()
for i in range(jobs.PREVIEWS_KEPT + 5):
    (store / f"p{i}.jpg").write_bytes(b"x")
    os.utime(store / f"p{i}.jpg", (1000 + i, 1000 + i))
(store / "now.tmp.jpg").write_bytes(b"x")
os.utime(store / "now.tmp.jpg", (1, 1))
jobs._prune_previews(store)
left = {f.name for f in store.glob("*.jpg")}
ok("the previews used last are kept, the oldest go", len(left) == jobs.PREVIEWS_KEPT + 1 and "p4.jpg" not in left and "p5.jpg" in left, str(len(left)))
ok("a preview that is still being drawn is left alone", "now.tmp.jpg" in left)
ok("there is room for every design of several clips", jobs.PREVIEWS_KEPT >= 10 * len(render.BUILDERS), f"{len(render.BUILDERS)} designs")

busy_dir, stop, errors = Path(WORK) / "previews_busy", threading.Event(), []
busy_dir.mkdir()


def _draw(n):                                  # what drawing previews does to the folder: a temporary file appears and is renamed
    i = 0
    while not stop.is_set():
        i += 1
        t = busy_dir / f"{n}_{i % 40}.tmp.jpg"
        try:
            t.write_bytes(b"x")
            t.replace(busy_dir / f"{n}_{i % 40}.jpg")
        except OSError:
            pass


def _prune():
    try:
        while not stop.is_set():
            jobs._prune_previews(busy_dir)
    except Exception as exc:
        errors.append(repr(exc))


crowd = [threading.Thread(target=_draw, args=(n,)) for n in range(2)] + [threading.Thread(target=_prune) for _ in range(2)]
for t in crowd:
    t.start()
time.sleep(2)
stop.set()
for t in crowd:
    t.join()
ok("previews made at the same time do not get in each other's way", not errors, str(errors[:1]))


print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
for x in FAIL:
    print("  FAILED:", x)
sys.stdout.flush()
os._exit(1 if FAIL else 0)
