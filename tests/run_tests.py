"""Runs the test suites, each against its own isolated server (own port, own data folder, stand-in AI).

    python tests/run_tests.py                 everything
    python tests/run_tests.py fixes types     only these
Two suites run side by side when this computer is not busy with something else, otherwise one after the other."""
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import psutil

ROOT = Path(__file__).resolve().parent.parent
VIDEO = ROOT / "data" / "test_footage" / "excerpt.mp4"
SUITES = {"presets": False, "fixes": False, "sync": False, "settings": False, "projects": True, "framing": True, "slides": True, "quality": True, "upscale": True, "types": True, "extras": True}      # needs a server?


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def old_project(data: Path) -> None:
    """A finished project as an earlier version of ChopScene saved it, to check that those still open and work."""
    d = data / "jobs" / "oldproject"
    (d / "clips").mkdir(parents=True)
    shutil.copy(VIDEO, d / "source.mp4")
    words = [{"w": f"word{i}", "s": round(i * .4, 2), "e": round(i * .4 + .3, 2)} for i in range(300)]
    (d / "words.json").write_text(json.dumps(words))
    clip = {"id": "c1", "name": "Old", "title": "Old", "start": 5.0, "end": 25.0, "format": "cinema", "status": "ready", "error": None,
            "message": "", "progress": 1.0, "version": 1, "custom_words": None, "stale": False}
    (d / "job.json").write_text(json.dumps({
        "id": "oldproject", "name": "Old", "filename": "old.mp4", "created": 1.0, "status": "ready", "stage": "render", "message": "Done",
        "progress": 1.0, "error": None, "link": None, "next_clip": 2, "clips": [clip],
        "source": {"file": "source.mp4", "duration": 150.0, "width": 1280, "height": 720, "has_audio": True},
        "options": {"provider": "deepseek", "model": None, "format": "cinema", "clip_length": "short", "whisper_model": "tiny",
                    "language": "en", "captions": True, "show_title": True, "outro": False, "test_mode": False}}))


def run(name: str) -> tuple[str, int, float, str]:
    t0 = time.time()
    work = Path(tempfile.mkdtemp(prefix=f"chopscene_{name}_"))
    data = work / "data"
    data.mkdir()
    env = {**os.environ, "CHOPSCENE_TEST_WORK": work.as_posix(), "CHOPSCENE_DATA": str(data), "CHOPSCENE_MOCK_LLM": "1",
           "CHOPSCENE_MOCK_LOG": str(work / "mock_prompts.jsonl"), "PYTHONIOENCODING": "utf-8", "PYTHONPATH": str(ROOT / "tests")}
    server = None
    try:
        if SUITES[name]:
            old_project(data)
            port = free_port()
            env["CHOPSCENE_TEST_URL"] = f"http://127.0.0.1:{port}"
            with open(work / "server.log", "w", encoding="utf-8") as log:
                server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(port)],
                                          cwd=ROOT, env=env, stdout=log, stderr=log)
            env["CHOPSCENE_TEST_PID"] = str(server.pid)
            for _ in range(240):
                try:
                    urllib.request.urlopen(env["CHOPSCENE_TEST_URL"] + "/api/resources", timeout=2)
                    break
                except OSError:
                    time.sleep(0.25)
            else:
                return name, 1, time.time() - t0, "the server did not start:\n" + (work / "server.log").read_text(encoding="utf-8")[-1500:]
        r = subprocess.run([sys.executable, str(ROOT / "tests" / f"test_{name}.py")], cwd=work, env=env, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", timeout=5400)
        return name, r.returncode, time.time() - t0, r.stdout + r.stderr
    except subprocess.TimeoutExpired as exc:
        return name, 1, time.time() - t0, f"no result after 90 minutes\n{exc.stdout or ''}"
    finally:
        if server:
            for p in psutil.Process(server.pid).children(recursive=True) if server.poll() is None else []:
                p.kill()
            server.kill()
            server.wait()
        shutil.rmtree(work, ignore_errors=True)


def main() -> int:
    wanted = sys.argv[1:] or list(SUITES)
    if bad := [w for w in wanted if w not in SUITES]:
        print("Unknown suite:", ", ".join(bad), "- choose from", ", ".join(SUITES))
        return 2
    if not VIDEO.exists():
        print(f"Put a talking-head video of at least 150 s (1280x720) at {VIDEO}")
        return 2
    busy = psutil.cpu_percent(interval=3)
    side_by_side = 2 if (psutil.cpu_count() or 1) >= 8 and busy < 50 and psutil.virtual_memory().available > 10 * 1024 ** 3 else 1
    print(f"Computer {busy:.0f} % busy: running {'two suites at a time' if side_by_side == 2 else 'one suite at a time'}", flush=True)
    failed = 0
    with ThreadPoolExecutor(side_by_side) as ex:
        for f in [ex.submit(run, w) for w in wanted]:
            name, code, took, out = f.result()
            lines = [x for x in out.splitlines() if x.strip()]
            total = next((x for x in reversed(lines) if " passed" in x), "no result")
            print(f"{'ok    ' if code == 0 else 'FAILED'} {name:10} {total.strip()}  ({took:.0f} s)", flush=True)
            if code:
                failed += 1
                shown = [x for x in lines if "FAIL" in x]
                print("\n".join("    " + x for x in (shown + lines[-12:])), flush=True)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
