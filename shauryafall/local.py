"""The local engine: a model in LM Studio on this PC. Sky Fall starts LM Studio's server and loads it.
It drives the same tools, with the same safety rules, as Claude does."""
import asyncio
import json
import shutil
import subprocess
import threading
from pathlib import Path

from .brain import PROMPT
from .nvidia import EXTRA, ApiError, NvidiaBrain

PORT = 1234
URL = f"http://127.0.0.1:{PORT}/v1/chat/completions"
NAME = "skyfall-local"       # what the loaded model is called in LM Studio
CONTEXT = 16384


def find_lms():
    """LM Studio's command line tool, or None."""
    own = Path.home() / ".lmstudio" / "bin" / "lms.exe"
    return str(own) if own.exists() else shutil.which("lms")


def lms(*args, timeout=60):
    exe = find_lms()
    if not exe:
        raise ApiError("LM Studio is not installed. Get it from lmstudio.ai and open it once.")
    try:
        r = subprocess.run([exe, *args], capture_output=True, encoding="utf-8", errors="replace",
                           timeout=timeout, creationflags=0x08000000)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise ApiError(f"LM Studio did not answer: {type(e).__name__}") from e
    if r.returncode:
        raise ApiError(f"LM Studio could not {args[0]}: {(r.stderr or r.stdout).strip()[-200:]}")
    return r.stdout


def listed(*args):
    try:
        return json.loads(lms(*args, "--json"))
    except ValueError as e:
        raise ApiError("LM Studio sent a list that made no sense.") from e


def pick(models, wanted=None):
    """The model named in the settings, else the smallest one that can see and use tools."""
    able = [m for m in models if m.get("type") == "llm" and m.get("vision") and m.get("trainedForToolUse")]
    if wanted:
        if any(m["modelKey"] == wanted for m in able):
            return wanted
        raise ApiError(f"LM Studio has no model {wanted!r} that can read screenshots and use tools.")
    if not able:
        raise ApiError("LM Studio has no model that can read screenshots and use tools. Download one in LM Studio.")
    return min(able, key=lambda m: m.get("sizeBytes", 0))["modelKey"]


class LocalBrain(NvidiaBrain):
    who = "The local model"
    backup, inline, prompt, only = None, True, PROMPT + EXTRA, ()
    model = NAME
    extra = {"reasoning_effort": "none"}       # long thinking took up to 90 seconds a step

    def __init__(self, server, settings, on_text, on_done, url=URL):
        super().__init__(server, settings, on_text, on_done, url=url, key="lm-studio")
        self.plain = True              # no NVIDIA-only settings
        self.patience = None           # a second copy of a slow request would only slow this PC more
        self.waits = (2, 5)
        self.starting, self.ours = threading.Lock(), False

    def explain(self, status, body=""):
        return f"LM Studio refused the request ({status}). {body[:160]}"

    def start_model(self):
        """Start the server and load the model, if that is not done already."""
        with self.starting:
            lms("server", "start", "--port", str(PORT))
            if any(m.get("identifier") == NAME for m in listed("ps")):
                return
            key = pick(listed("ls"), self.s.get("local_model"))
            lms("load", key, "--identifier", NAME, "-c", str(CONTEXT), "-y", timeout=300)
            self.ours = True

    def warm(self):
        super().warm()
        threading.Thread(target=self._early, daemon=True).start()     # ready before the first task

    def _early(self):
        try:
            self.start_model()
        except ApiError as e:
            print(f"LOCAL MODEL: {e}", flush=True)      # the first task tries again and shows the reason

    async def _use(self, fn):
        """Small local models miss small targets, so they may only act on controls by element id."""
        try:
            args = json.loads(fn.get("arguments") or "{}")
        except ValueError:
            args = {}
        if any(args.get(k) is not None for k in ("x", "y", "x1", "y1")):
            self.failed = True
            return "x and y are not allowed with this model, they miss. Use an element id from the list.", None
        return await super()._use(fn)

    async def _solve(self, text):
        await asyncio.get_running_loop().run_in_executor(None, self.start_model)
        return await super()._solve(text)

    def close(self):
        """Free the graphics memory, but only if Sky Fall loaded the model."""
        if self.ours:
            try:
                lms("unload", NAME, timeout=30)
            except ApiError:
                pass
            self.ours = False
