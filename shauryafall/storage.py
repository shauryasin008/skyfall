"""Storage clean-up: finds files that are probably not needed, shows them, and moves only what the user approves to the Recycle Bin.
File names and contents stay on this PC."""
import ctypes
import hashlib
import os
import re
import stat
import tempfile
import threading
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from ctypes import wintypes
from dataclasses import dataclass
from pathlib import Path

from .models import multi
from .team import Stopped

DAY, MB = 86400, 1024 * 1024
SETUP = {".exe", ".msi", ".msix", ".iso", ".zip", ".rar", ".7z"}
# Folders of programs and projects: a file missing there can break something.
SKIP = {".git", "node_modules", "venv", ".venv", "site-packages", "__pycache__", "appdata", "$recycle.bin", "windows", "program files",
        "program files (x86)", "programdata"}
CLOUD = 0x1000 | 0x40000 | 0x400000        # only in OneDrive: reading it would download it
WANTS = re.compile(r"(?=.*(?:\b(?:storage|disk|space|c drive)\b|स्टोरेज|डिस्क|स्पेस))"
                   r"(?=.*(?:\b(?:clean\w*|free up|full|clear|bhar|saaf|khali)\b|क्लीन|साफ|खाली|भर|फुल))", re.I | re.S)


def wants(text):
    return bool(WANTS.search(text))


@dataclass
class Found:
    path: Path
    size: int
    changed: float
    why: str
    tick: bool             # ticked at first: only what is surely left over


def size_text(n):
    return f"{n / 1024 ** 3:.1f} GB" if n >= 1024 ** 3 else f"{n / MB:.0f} MB" if n >= MB else f"{max(1, n // 1024)} KB"


def places():
    from PySide6.QtCore import QStandardPaths as Q
    out = {}
    for name, kind in (("Downloads", Q.DownloadLocation), ("Desktop", Q.DesktopLocation), ("Documents", Q.DocumentsLocation),
                       ("Videos", Q.MoviesLocation), ("Pictures", Q.PicturesLocation), ("Music", Q.MusicLocation)):
        if p := Q.writableLocation(kind):
            out[name] = Path(p)
    out["Temporary files"] = Path(tempfile.gettempdir())
    return out


class Cleaner:
    """Has the same shape as Team: crew, run(request), stop(). One worker for each folder."""
    COLOURS = ("#FF5A3C", "#2F9BFF", "#22C55E", "#A855F7", "#FACC15", "#EC4899", "#14B8A6")

    def __init__(self, settings, show, folders=None):
        self.show, self.folders = show, folders or places()
        self.stopped = threading.Event()
        self.crew = list(zip(self.folders, self.COLOURS))
        self.side = len(self.crew) if multi(settings) else 1

    def stop(self):
        self.stopped.set()

    def _walk(self, root):
        stack = [root]
        while stack:
            if self.stopped.is_set():
                raise Stopped
            try:
                with os.scandir(stack.pop()) as entries:
                    inside = list(entries)
            except OSError:
                continue
            if any(e.name == ".git" for e in inside):       # a project: leave all of it alone
                continue
            for e in inside:
                try:
                    st = e.stat(follow_symlinks=False)
                    if st.st_file_attributes & (stat.FILE_ATTRIBUTE_REPARSE_POINT | stat.FILE_ATTRIBUTE_SYSTEM | CLOUD) and not (
                            e.is_dir(follow_symlinks=False) and not e.is_symlink() and not e.is_junction()):
                        continue
                    if e.is_dir(follow_symlinks=False):
                        if e.name.lower() not in SKIP and not e.is_junction():
                            stack.append(e.path)
                    elif len(e.path) < 250 and st.st_size:
                        yield Path(e.path), st
                except OSError:
                    continue

    def _scan(self, job):
        n, (name, root) = job
        self.show(n, "searching")
        got, seen, now = [], [], time.time()
        for count, (p, st) in enumerate(self._walk(root)):
            if count % 2000 == 1999:
                self.show(n, f"{count + 1} files")
            old = (now - max(st.st_mtime, st.st_ctime)) / DAY
            if name == "Temporary files":
                if old > 3:
                    got.append(Found(p, st.st_size, st.st_mtime, "Temporary file", True))
                continue
            if name == "Downloads" and p.suffix.lower() in SETUP and old > 14:
                got.append(Found(p, st.st_size, st.st_mtime, "Old installer or archive", False))
            elif st.st_size > 300 * MB and old > 60:
                got.append(Found(p, st.st_size, st.st_mtime, f"Big, not changed for {old:.0f} days", False))
            seen.append((p, st))
        self.show(n, "done")
        return got, seen

    def run(self, request=""):
        with ThreadPoolExecutor(self.side) as pool:
            parts = list(pool.map(self._scan, enumerate(self.folders.items())))
        got = {f.path: f for part, _ in parts for f in part}
        sizes = defaultdict(dict)
        for _, seen in parts:
            for p, st in seen:
                if st.st_size > 5 * MB:
                    sizes[st.st_size][os.path.normcase(p)] = (p, st)
        same = [list(g.values()) for g in sizes.values() if len(g) > 1]
        for i, group in enumerate(same):
            self.show(0, f"comparing {i + 1}/{len(same)}")
            alike = defaultdict(list)
            for p, st in group:
                if h := self._hash(p):
                    alike[h].append((st.st_mtime, p, st))
            for copies in alike.values():
                first, *rest = sorted(copies, key=lambda c: (c[0], str(c[1])))
                got.pop(first[1], None)             # one copy always stays, whatever else it matched
                for _, p, st in rest:
                    got[p] = Found(p, st.st_size, st.st_mtime, f"Same as {first[1].name} in {first[1].parent.name}", False)
        return sorted(got.values(), key=lambda f: -f.size)

    def _hash(self, p):
        h = hashlib.blake2b()
        try:
            with open(p, "rb") as f:
                while block := f.read(4 * MB):
                    if self.stopped.is_set():
                        raise Stopped
                    h.update(block)
        except OSError:
            return None
        return h.digest()


class _Op(ctypes.Structure):
    _fields_ = [("hwnd", wintypes.HWND), ("func", wintypes.UINT), ("src", ctypes.c_void_p), ("dst", ctypes.c_void_p),
                ("flags", ctypes.c_ushort), ("aborted", wintypes.BOOL), ("names", ctypes.c_void_p), ("title", wintypes.LPCWSTR)]


def recycle(found):
    """Move these files to the Recycle Bin. A file that changed since the search stays. Returns (files, bytes) moved."""
    paths = []
    for f in found:
        try:
            st = f.path.stat()
            if (st.st_size, st.st_mtime) == (f.size, f.changed):
                paths.append(f)
        except OSError:
            continue
    done, freed = 0, 0
    for i in range(0, len(paths), 200):
        batch = paths[i:i + 200]
        names = ctypes.create_unicode_buffer("\0".join(str(f.path) for f in batch) + "\0\0")
        # recycle, no questions for each file, no windows, but warn before anything would be deleted for good
        op = _Op(None, 3, ctypes.cast(names, ctypes.c_void_p), None, 0x40 | 0x10 | 0x400 | 0x4 | 0x4000, False, None, None)
        ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
        for f in batch:
            if not f.path.exists():
                done, freed = done + 1, freed + f.size
    return done, freed
