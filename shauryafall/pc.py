"""How the PC is doing: processor, memory, graphics card, disk, network and the busiest apps. Read from Windows itself, stays here."""
import ctypes
import os
import shutil
import time
from collections import defaultdict
from ctypes import byref, wintypes as w

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
k32.OpenProcess.restype = k32.CreateToolhelp32Snapshot.restype = w.HANDLE
for _f in (k32.CloseHandle, k32.GetProcessTimes, k32.K32GetProcessMemoryInfo, k32.Process32FirstW, k32.Process32NextW):
    _f.argtypes = None


class _Memory(ctypes.Structure):
    _fields_ = [("size", w.DWORD), ("load", w.DWORD), *((n, ctypes.c_uint64) for n in ("total", "free", "a", "b", "c", "d", "e"))]


class _Entry(ctypes.Structure):
    _fields_ = [("size", w.DWORD), ("usage", w.DWORD), ("pid", w.DWORD), ("heap", ctypes.c_size_t), ("module", w.DWORD), ("threads", w.DWORD),
                ("parent", w.DWORD), ("base", w.LONG), ("flags", w.DWORD), ("exe", w.WCHAR * 260)]


class _Used(ctypes.Structure):
    _fields_ = [("size", w.DWORD), ("faults", w.DWORD), *((n, ctypes.c_size_t) for n in ("peak", "now", "a", "b", "c", "d", "e", "f"))]


class _Pair(ctypes.Structure):
    _fields_ = [("a", ctypes.c_uint), ("b", ctypes.c_uint)]


class _Gpu(ctypes.Structure):
    _fields_ = [("total", ctypes.c_uint64), ("free", ctypes.c_uint64), ("used", ctypes.c_uint64)]


def _t(ft):
    return ft.dwHighDateTime << 32 | ft.dwLowDateTime


class Monitor:
    """Call read() about once a second, always from the same thread."""
    def __init__(self):
        self.cpu_was, self.apps_was, self.at = None, {}, 0.0
        self.nv = self.card = None
        self.gpu_name = ""
        try:
            nv = ctypes.CDLL(os.path.join(os.environ["SystemRoot"], "System32", "nvml.dll"))
            card, name = ctypes.c_void_p(), ctypes.create_string_buffer(96)
            if nv.nvmlInit_v2() == 0 and nv.nvmlDeviceGetHandleByIndex_v2(0, byref(card)) == 0:
                nv.nvmlDeviceGetName(card, name, 96)
                self.nv, self.card, self.gpu_name = nv, card, name.value.decode(errors="replace").replace("NVIDIA ", "").replace(" Laptop GPU", "")
        except (OSError, KeyError, AttributeError):
            pass                       # no NVIDIA card: that gauge is left out

    def _cpu(self):
        idle, kernel, user = w.FILETIME(), w.FILETIME(), w.FILETIME()
        k32.GetSystemTimes(byref(idle), byref(kernel), byref(user))
        now = _t(idle), _t(kernel) + _t(user)
        was, self.cpu_was = self.cpu_was or now, now
        span = now[1] - was[1]
        return max(0.0, 100 * (1 - (now[0] - was[0]) / span)) if span else 0.0

    def _gpu(self):
        if not self.nv:
            return None
        load, mem, heat = _Pair(), _Gpu(), ctypes.c_uint()
        if self.nv.nvmlDeviceGetUtilizationRates(self.card, byref(load)):
            return None
        self.nv.nvmlDeviceGetMemoryInfo(self.card, byref(mem))
        self.nv.nvmlDeviceGetTemperature(self.card, 0, byref(heat))
        return dict(name=self.gpu_name, load=load.a, used=mem.used, total=mem.total, heat=heat.value)

    def _apps(self, span):
        """[(name, share of the whole processor, bytes)], the busiest first."""
        snap, e = w.HANDLE(k32.CreateToolhelp32Snapshot(2, 0)), _Entry()
        e.size = ctypes.sizeof(e)
        spent, size, seen = defaultdict(int), defaultdict(int), {}
        more = k32.Process32FirstW(snap, byref(e))
        while more:
            if h := k32.OpenProcess(0x1000, False, e.pid):
                h = w.HANDLE(h)
                t = [w.FILETIME() for _ in range(4)]
                used = _Used()
                if e.pid and k32.GetProcessTimes(h, *map(byref, t)):
                    key, total = (e.pid, _t(t[0])), _t(t[2]) + _t(t[3])
                    name = e.exe[:-4] if e.exe.lower().endswith(".exe") else e.exe
                    seen[key] = total
                    spent[name] += max(0, total - self.apps_was.get(key, total))
                    if k32.K32GetProcessMemoryInfo(h, byref(used), ctypes.sizeof(used)):
                        size[name] += used.now
                k32.CloseHandle(h)
            more = k32.Process32NextW(snap, byref(e))
        k32.CloseHandle(snap)
        self.apps_was = seen
        whole = max(span, 0.001) * 1e7 * (os.cpu_count() or 1)
        return sorted(((n, min(100.0, 100 * spent[n] / whole), size[n]) for n in size), key=lambda x: (-round(x[1], 1), -x[2]))

    def read(self):
        now = time.monotonic()
        span, self.at = now - (self.at or now), now
        m = _Memory()
        m.size = ctypes.sizeof(m)
        k32.GlobalMemoryStatusEx(byref(m))
        disk = shutil.disk_usage(os.environ.get("SystemDrive", "C:") + "\\")
        return dict(cpu=self._cpu(), used=m.total - m.free, total=m.total, gpu=self._gpu(), disk_used=disk.used, disk=disk.total,
                    apps=self._apps(span)[:8])
