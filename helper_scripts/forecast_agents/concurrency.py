"""PROCEDURAL. Share three live dispatch slots across local forecast workers."""
from contextlib import contextmanager
import fcntl
from functools import wraps
from pathlib import Path
import time


SLOT_RETRY_SECONDS = 0.1

LIMIT = 3


@contextmanager
def live_slot():
    # A separate file descriptor per caller covers processes and worker threads.
    # The operating system releases the lock even if a worker exits abruptly.
    directory = Path.home() / ".cache" / "atlantic-forecast" / "dispatch"
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    while True:
        for number in range(LIMIT):
            with (directory / str(number)).open("a") as handle:
                try:
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    continue
                yield
                return
        time.sleep(SLOT_RETRY_SECONDS)


def install_limits():
    # Keep archived transport and SDK sources byte-identical for hash-bound replays.
    from . import transport
    original_post = transport._post

    @wraps(original_post)
    def post(*args, **kwargs):
        with live_slot():
            return original_post(*args, **kwargs)

    transport._post = post

    from importlib.util import find_spec
    if not all(find_spec(package) for package in ("agents", "httpx2", "openai", "PIL", "jsonschema")):
        return
    from .visual_sdk import VisualAgentsSDK
    original_run = VisualAgentsSDK._run_sdk

    @wraps(original_run)
    async def run(self, *args, **kwargs):
        # The runner starts one event loop per worker. A single slot covers
        # the sequential analyst, advisor and final analyst requests together.
        with live_slot():
            return await original_run(self, *args, **kwargs)

    VisualAgentsSDK._run_sdk = run
