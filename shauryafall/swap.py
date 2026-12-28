"""Changes the installed Sky Fall for a new build while it is closed. Runs outside the app, with plain Python only.
The old version is deleted only after the new one has started and stayed up; until then any problem brings the old one back.
Run: python swap.py job.json"""
import ctypes
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

TRIES, WAIT = 40, 90                    # half seconds for a file to come free; seconds for the new version to start


def insist(fn, *args):
    """Windows keeps files of a closed program locked for a moment."""
    for i in range(TRIES):
        try:
            return fn(*args)
        except OSError:
            if i == TRIES - 1:
                raise
            time.sleep(0.5)


def wait_gone(pid, seconds):
    k = ctypes.windll.kernel32
    k.OpenProcess.restype = ctypes.c_void_p
    h = k.OpenProcess(0x00100000, False, pid)
    if not h:
        return True
    try:
        return k.WaitForSingleObject(ctypes.c_void_p(h), int(seconds * 1000)) == 0
    finally:
        k.CloseHandle(ctypes.c_void_p(h))


def move_all(src, dst):
    dst.mkdir(parents=True, exist_ok=True)
    for child in list(src.iterdir()):               # the folder itself stays: another program may be standing in it
        insist(os.rename, child, dst / child.name)


def empty(folder):
    for child in list(folder.iterdir()):
        insist(shutil.rmtree if child.is_dir() else os.unlink, child)


def start(exe, args):
    return subprocess.Popen([str(exe), *args], cwd=str(Path(exe).parent), creationflags=0x00000008 | 0x00000200)


def came_up(p, mark, seconds):
    end = time.time() + seconds
    while time.time() < end:
        try:
            if int(mark.read_text("utf-8")) == p.pid:
                return True
        except (OSError, ValueError):
            pass
        if p.poll() is not None:
            return False
        time.sleep(0.3)
    return False


def put_source(source, new, changes):
    """The changed files go into the source folder; the old ones are gone after this."""
    for name in changes["write"]:
        to = source / name
        to.parent.mkdir(parents=True, exist_ok=True)
        part = to.with_name(to.name + ".part")
        shutil.copyfile(new / name, part)
        insist(os.replace, part, to)
    for name in changes["delete"]:
        (source / name).unlink(missing_ok=True)


def swap(job):
    app, built, old = Path(job["app"]), Path(job["built"]), Path(job["old"])
    exe, mark = app / job["exe"], Path(job["mark"])
    if not wait_gone(job["pid"], 60):
        return "the running version did not close"
    if old.exists():
        shutil.rmtree(old)
    mark.unlink(missing_ok=True)
    p = None
    try:
        move_all(app, old)
        shutil.copytree(built, app, dirs_exist_ok=True)
        p = start(exe, ["--customized", *job["args"]])
        if not came_up(p, mark, job.get("wait", WAIT)):
            raise RuntimeError("the new version did not start")
        put_source(Path(job["source"]), Path(job["new"]), job["changes"])
    except Exception as e:
        if p and p.poll() is None:
            p.kill()
            p.wait(10)
        if old.exists() and any(old.iterdir()):
            kept = {c.name for c in old.iterdir()}
            for child in list(app.iterdir()):
                if child.name in kept or (built / child.name).exists() and p:
                    insist(shutil.rmtree if child.is_dir() else os.unlink, child)
            move_all(old, app)
        start(exe, ["--rolled-back", *job["args"]])
        return f"{type(e).__name__}: {e}"
    shutil.rmtree(old, ignore_errors=True)
    return ""


if __name__ == "__main__":
    file = Path(sys.argv[1])
    said = swap(json.loads(file.read_text("utf-8")))
    file.with_name("swap.log").write_text(said or "ok", "utf-8")
