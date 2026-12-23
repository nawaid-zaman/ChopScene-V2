"""Shared by the test suites: where things are, and the isolated server run_tests.py started for this suite."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
B = os.environ.get("CHOPSCENE_TEST_URL", "")
WORK = os.environ.get("CHOPSCENE_TEST_WORK", "")               # this suite's own folder
DATA = WORK + "/data/jobs"
LOG = WORK + "/mock_prompts.jsonl"
PATIENCE = 4                 # waiting limits are for an idle computer; a busy one gets this many times longer
VIDEO = (ROOT / "data" / "test_footage" / "excerpt.mp4").as_posix()


def server_programs(name: str) -> int:
    """How many programs called `name` this suite's server has running (other suites and the real app do not count)."""
    import psutil
    try:
        kids = psutil.Process(int(os.environ["CHOPSCENE_TEST_PID"])).children(recursive=True)
    except psutil.NoSuchProcess:
        return 0
    n = 0
    for k in kids:
        try:
            n += k.name().lower().startswith(name)
        except psutil.NoSuchProcess:
            pass
    return n
