"""Customize: the user says what should change and Sky Fall changes itself.
Claude edits a copy of the code. The copy is tested, built and started once before anything the user has is touched;
then swap.py puts it in place and deletes the old version, or brings the old version back if the new one does not start."""
import difflib
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .brain import find_claude
from .config import HOME
from .models import strong

WORK = Path(tempfile.gettempdir()) / "skyfall-customize"       # outside OneDrive: the build is large
FILES = HOME / "customize"                                     # the job for swap.py, what changed, what waits
APP, EXE = Path.home() / "SkyFall", "Sky Fall.exe"
PYTHON = HOME / "venv" / "Scripts" / "python.exe"
MARK = HOME / "started"
SKIP = {".git", ".venv", ".github", "__pycache__", ".pytest_cache", "graphify-out", "build", "dist"}
MAY = ("shauryafall/", "tests/", "README.md", "ARCHITECTURE.md")
# What keeps the user safe, and what brings the old version back. Customize never changes these.
LOCKED = {f"shauryafall/{n}.py" for n in ("customize", "swap", "safety", "private", "guard")} | {
    f"tests/test_{n}.py" for n in ("customize", "safety", "private", "guard")}
FIXES = 2
QUIET = 0x08000000

PROMPT = """You change the program "Sky Fall", a Windows voice agent, for its owner. Its whole source code is in the current folder:
the package shauryafall/ and tests/. The owner speaks (often Hindi or Hinglish) and is not a programmer. Speech recognition may have misheard words.

- First decide whether the words ask for a change to Sky Fall itself: how it looks, behaves, answers, a new skill or command. If they do not
  (an order to do something on the PC, talk between people, noise), change nothing and reply only: NOT_A_CHANGE
- Otherwise make the change completely, wired up so it works at once. Read ARCHITECTURE.md first, then only the files you need.
  Keep it as small as it can be and keep everything else working as it does.
- Match the code around you. Text the user sees is short, plain English. Prompts for Sky Fall's own AI are in shauryafall/brain.py, its tools in
  shauryafall/server.py, spoken shortcuts in shauryafall/quick.py, the menu and pill in shauryafall/__main__.py and shauryafall/ui.py.
- Add or adjust a small test in tests/ for what you changed. Never remove or weaken a test only to get it to pass.
- You cannot run anything. The tests are run for you afterwards and you hear about failures.
- Only packages that are already imported somewhere in the code are available. No new packages and no downloads.
- These files are locked and any edit to them is thrown away: {locked}. Never work around what they protect: asking before risky actions,
  passwords and keys, and private people. If the wish needs that, change nothing and reply: CANNOT: and the reason in one sentence.
- Never write names of people, passwords, keys or other private details into the code.
- LAST_CHANGE.diff, when it exists, is the change made before this one. Read it when the owner wants that undone or adjusted.
- When finished, reply with one or two short English sentences for the owner: what is different now and how to use it. No file names."""


class Stopped(Exception):
    pass


class Failed(Exception):
    """The message is for the user."""


def source():
    """The folder with the code this Sky Fall was built from, or None (a downloaded one has no code beside it)."""
    try:
        p = Path((HOME / "source.txt").read_text("utf-8").strip())
    except OSError:
        return None
    return p if (p / "build.py").exists() and (p / "shauryafall" / "__main__.py").exists() and PYTHON.exists() else None


def files(root):
    """{relative name: hash} of the code."""
    out = {}
    for at, dirs, names in os.walk(root):
        dirs[:] = [d for d in dirs if d not in SKIP]
        for n in names:
            p = Path(at) / n
            if p.suffix not in (".pyc", ".part") and n != "LAST_CHANGE.diff":
                out[p.relative_to(root).as_posix()] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


def allowed(name):
    return name.startswith(MAY) and name not in LOCKED


def changes(before, after):
    return {"write": sorted(n for n in after if before.get(n) != after[n]), "delete": sorted(n for n in before if n not in after)}


def clean_env(**more):
    """Without the marks of the packaged app and of a surrounding Claude, so what is started behaves as if started by hand."""
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(
        ("ANTHROPIC_", "CLAUDE_CODE_", "CLAUDECODE", "_PYI", "_MEI", "QT_", "QML", "PYSIDE", "PYTHONHOME", "PYTHONPATH"))}
    env.update(PYINSTALLER_RESET_ENVIRONMENT="1", PYTHONUTF8="1", **more)
    return env


def free_dlls():
    """A packaged app hands its own DLL folder to every program it starts; another Python would load the wrong files from it."""
    if getattr(sys, "frozen", False):
        import ctypes
        ctypes.windll.kernel32.SetDllDirectoryW(None)


class Customizer:
    def __init__(self, settings, tell):
        """tell(kind, words): "work" what it does now, "done"/"error" the end, "other" words that were no wish, "ready" the swap can happen."""
        self.s, self._tell = settings, tell
        self.wishes, self.busy, self.job = deque(), False, None
        self.stopped, self.procs, self.lock = threading.Event(), set(), threading.Lock()

    def tell(self, kind, words):
        if kind in ("work", "error"):            # the user's own words stay out of the log
            print(f"{time.strftime('%X')} CUSTOMIZE {kind}: {words}", flush=True)
        self._tell(kind, words)

    def ask(self, text):
        if not source():
            return self.tell("error", "Customize needs the code Sky Fall was built from, and it is not on this PC.")
        with self.lock:
            self.wishes.append(text)
            if self.busy:
                return self.tell("work", "Noted. I will do that too.")
            self.busy = True
            self.stopped.clear()
        threading.Thread(target=self._work, daemon=True).start()

    def stop(self):
        self.stopped.set()
        with self.lock:
            self.wishes.clear()
            if self.job:                         # it only waited for the swap; otherwise the worker ends by itself
                self.job, self.busy = None, False
            for p in self.procs:
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True, creationflags=QUIET)

    def _work(self):
        try:
            said = self._change()
        except Stopped:
            said = None
        except Failed as e:
            said = None
            self.tell("error", str(e))
        except Exception as e:
            said = None
            print("customize:", type(e).__name__, str(e)[:200], flush=True)
            self.tell("error", "The change did not work out. Nothing was changed.")
        with self.lock:
            left = bool(self.wishes)             # a stop clears them, so these came after it
            said = None if self.stopped.is_set() else said
            self.busy = left or bool(said)
            if not said:
                self.job = None
        if left:
            self.stopped.clear()
            return self._work()
        if said:
            self.tell("ready", said)

    def _change(self):
        src, new = source(), WORK / "new"
        before = files(src)
        if new.exists():
            shutil.rmtree(new)
        shutil.copytree(src, new, ignore=shutil.ignore_patterns(*SKIP, "*.pyc"))
        FILES.mkdir(parents=True, exist_ok=True)
        if (FILES / "last.diff").exists():
            shutil.copyfile(FILES / "last.diff", new / "LAST_CHANGE.diff")
        said, asked = [], []
        while True:
            while self.wishes:
                wish = self.wishes.popleft()
                self.tell("work", "Changing myself")
                reply = self.claude(new, f"The owner said: {wish}")
                if "NOT_A_CHANGE" in reply:
                    self.tell("other", wish)
                    continue
                if reply.startswith("CANNOT"):
                    self.tell("error", reply.partition(":")[2].strip() or "I cannot change that.")
                    continue
                said.append(reply)
                asked.append(wish)
            self.keep_locked(src, new)
            if not said or not any(changes(before, files(new)).values()):
                if said:
                    raise Failed("Nothing needed to change. " + said[-1])
                return None
            with ThreadPoolExecutor(1) as side:
                build = side.submit(self.build, new)                 # at the same time, it saves a minute
                broken = self.tests(new)
                for _ in range(FIXES):
                    if not broken:
                        break
                    self.tell("work", "Repairing the change")
                    self.claude(new, f"The owner said: {' / '.join(asked)}\nYou made this change already. These tests fail now. "
                                     f"Repair the change:\n{broken}")
                    self.keep_locked(src, new)
                    build.exception()
                    build = side.submit(self.build, new)
                    broken = self.tests(new)
                if broken:
                    print("customize tests:", broken[-600:], flush=True)
                    raise Failed("The change broke something, so I threw it away. Nothing was changed.")
                self.tell("work", "Tests passed. Building")
                build.result()
            if not self.wishes:
                break
        if files(src) != before:
            raise Failed("The code was changed by someone else meanwhile. Say it again.")
        self.tell("work", "Trying the new version")
        built = WORK / "build" / "dist" / "Sky Fall"
        if self.run([built / EXE, "--selftest", "--offline"], built, 180)[0]:
            raise Failed("The new version did not pass its own check, so I threw it away. Nothing was changed.")
        what = changes(before, files(new))
        (FILES / "next.diff").write_text(diff(src, new, what), "utf-8")
        if self.stopped.is_set():
            raise Stopped
        self.job = {"app": str(APP), "exe": EXE, "built": str(built), "old": str(APP.with_name("SkyFall.old")), "mark": str(MARK),
                    "source": str(src), "new": str(new), "changes": what}
        return " ".join(said)

    def keep_locked(self, src, new):
        """Whatever may not change is put back as it was."""
        was, now = files(src), files(new)
        what = changes(was, now)
        for n in what["write"] + what["delete"]:
            if not allowed(n):
                if n in was:
                    shutil.copyfile(src / n, new / n)
                else:
                    (new / n).unlink()

    # ---- the programs it runs --------------------------------------------
    def run(self, cmd, cwd, seconds, text=None, **env):
        if self.stopped.is_set():
            raise Stopped
        free_dlls()
        p = subprocess.Popen([str(c) for c in cmd], cwd=cwd, env=clean_env(**env), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, encoding="utf-8", errors="replace", creationflags=QUIET)
        with self.lock:
            self.procs.add(p)
        try:
            out, _ = p.communicate(text, timeout=seconds)
        except subprocess.TimeoutExpired:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True, creationflags=QUIET)
            p.communicate()
            return 1, "It took too long."
        finally:
            with self.lock:
                self.procs.discard(p)
        if self.stopped.is_set():
            raise Stopped
        return p.returncode, out

    def claude(self, new, text):
        """It can read and edit inside the copy, and nothing else: no commands, no web, no other folder."""
        model = self.s["model"] if strong(self.s["model"]) else "claude-opus-5-6"
        sys_file = WORK / "prompt.txt"
        sys_file.write_text(PROMPT.format(locked=", ".join(sorted(LOCKED))), "utf-8")
        code, out = self.run(
            [find_claude(), "-p", "--output-format", "json", "--model", model, "--effort", "medium", "--tools", "Read,Edit,Write,Glob,Grep",
             "--permission-mode", "acceptEdits", "--strict-mcp-config", "--setting-sources", "", "--disable-slash-commands",
             "--no-session-persistence", "--system-prompt-file", sys_file], new, 900, text)
        try:
            got = json.loads(out[out.index("{"):])
        except ValueError:
            got = {}
        if code or got.get("is_error") or not got.get("result"):
            raise Failed(f"Claude could not make the change: {str(got.get('result') or out)[:160]}")
        return got["result"].strip()

    def tests(self, new):
        """"" when everything passes, else the end of what went wrong."""
        self.tell("work", "Testing the change")
        for cmd, sec in (([PYTHON, "-m", "pytest", "tests", "-q", "-x", "--tb=short", "-W", "ignore"], 300),
                         ([PYTHON, "-m", "tests.app_smoke", "claude"], 120)):
            code, out = self.run(cmd, new, sec)
            if code:
                return out[-5000:]
        return ""

    def build(self, new):
        code, out = self.run([PYTHON, "build.py", "--no-install"], new, 900, FALL_BUILD=str(WORK / "build"))
        if code:
            print("customize build:", out[-600:], flush=True)
            raise Failed("The new version could not be built, so I threw it away. Nothing was changed.")

    def hand_over(self, args):
        """The last step: this app closes right after, and swap.py does the rest."""
        job = {**self.job, "pid": os.getpid(), "args": args}
        file = FILES / "job.json"
        file.write_text(json.dumps(job), "utf-8")
        free_dlls()
        subprocess.Popen([str(PYTHON), str(Path(job["new"]) / "shauryafall" / "swap.py"), str(file)], cwd=HOME, env=clean_env(),
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=QUIET | 0x00000200)


def diff(src, new, what):
    def lines(p):
        try:
            return p.read_text("utf-8").splitlines(keepends=True)
        except (OSError, ValueError):
            return []
    return "".join(x for n in what["write"] + what["delete"] for x in difflib.unified_diff(lines(src / n), lines(new / n), n, n))


def keep_said(words):
    FILES.mkdir(parents=True, exist_ok=True)
    (FILES / "said.txt").write_text(words, "utf-8")


def after_start(ok):
    """What to tell the user in the first moments after a swap."""
    if not ok:
        return "The new version did not start, so I am back as I was. Nothing was changed."
    if (FILES / "next.diff").exists():
        os.replace(FILES / "next.diff", FILES / "last.diff")
    try:
        return (FILES / "said.txt").read_text("utf-8")
    except OSError:
        return "I changed myself."


def started():
    MARK.write_text(str(os.getpid()), "utf-8")
