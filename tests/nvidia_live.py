"""Real NVIDIA model, real clicks, on a window with painted buttons only; the rest of the screen is blacked out.
Run: python -m tests.nvidia_live   Uses your free NVIDIA key and borrows the mouse for a moment."""
import ctypes
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from shauryafall.brain import HEARD
from shauryafall.control import Control, ControlError
from shauryafall.nvidia import NvidiaBrain
from shauryafall.server import Server
from tests.live import FakeUI

TASKS = [("Click Rotate", ["Rotate"]), (HEARD + "Export button dabao", ["Export"]), ("Press Crop and then press Cancel", ["Crop", "Cancel"]),
         (HEARD + "hey guys welcome back, smash that like button", []), ("Click the red ball", ["ball"])]


def idle():
    class Last(ctypes.Structure):
        _fields_ = [("size", ctypes.c_uint), ("at", ctypes.c_uint)]
    last = Last(8, 0)
    ctypes.windll.user32.GetLastInputInfo(ctypes.byref(last))
    return (ctypes.windll.kernel32.GetTickCount() - last.at) / 1000


def main():
    end = time.time() + 480
    while idle() < 15 and time.time() < end:          # not while someone is using the PC
        time.sleep(1)
    out = Path(tempfile.mkdtemp()) / "out.txt"
    fx = subprocess.Popen([sys.executable, str(Path(__file__).with_name("painted.py")), str(out)])
    time.sleep(2)
    c = Control(threading.Event(), lambda: True)
    for name in ("click", "type", "press", "scroll", "drag", "open"):
        def only(*a, real=getattr(c, name), **k):
            if c.front()[2] != "Painted Fixture":
                raise ControlError("Only the Painted Fixture window may be used. Stop now.")
            return real(*a, **k)
        setattr(c, name, only)
    s = {"mode": "do", "ask_less": True, "engine": "nvidia", "front_window_only": True}
    srv = Server(c, FakeUI(), s)
    srv.start()
    for name in ("note", "learn", "show_notes", "chat_start", "tell"):          # nothing of a test goes into the user's notes
        srv.mcp._tool_manager._tools.pop(name, None)
    done, res = threading.Event(), []
    b = NvidiaBrain(srv, s, lambda t: print("  says:", t, flush=True), lambda _, t, bad, left: (res.append(t), done.set()))
    good, real = 0, b._use

    async def use(fn):
        note, img = await real(fn)
        print("  ", fn["name"], fn.get("arguments", "")[:120], "->", note[:700].replace("\n", " | "), flush=True)
        return note, img
    b._use = use
    try:
        for ask, want in TASKS:
            try:
                srv.pool.submit(c.focus_window, "Painted Fixture").result(10)
            except ControlError as e:
                print("RESULT SKIPPED", ask, e, flush=True)
                continue
            out.unlink(missing_ok=True)
            done.clear()
            t0 = time.time()
            b.send(ask)
            done.wait(40)
            got = out.read_text().split() if out.exists() else []
            good += got == want
            print("RESULT", "OK" if got == want else "FAIL", f"{time.time() - t0:.1f} s", ask, got, repr(res[-1] if res else ""), flush=True)
    finally:
        fx.kill()
    print(f"{good} of {len(TASKS)}")
    sys.stdout.flush()
    os._exit(0)


if __name__ == "__main__":
    main()
