"""Browser windows for the helpers, one each, so several can work on the web at the same time.
They run in a browser profile of their own: none of the user's sign-ins, cookies or tabs are in it.
A helper can only go to public web pages, scroll and read. It cannot type, press buttons or download."""
import base64
import ipaddress
import json
import os
import re
import secrets
import socket
import struct
import subprocess
import threading
import time
from concurrent.futures import Future
from pathlib import Path
from urllib.parse import quote_plus, urlparse
from urllib.request import ProxyHandler, build_opener

from .config import HOME
from .control import default_browser

PROFILE = HOME / "browser"
CHROMIUM = {"chrome.exe", "msedge.exe", "brave.exe", "vivaldi.exe"}
# What a page says, its links, and where things are on the screen (real pixels), for the arrow.
READ = r"""(() => {
  const side = (outerWidth - innerWidth) / 2, top = outerHeight - innerHeight - side, k = devicePixelRatio;
  const at = r => [Math.round((screenX + side + r.x + Math.min(r.width / 2, 60)) * k), Math.round((screenY + top + r.y + r.height / 2) * k)];
  const seen = r => r.width > 8 && r.height > 6 && r.y > 0 && r.y < innerHeight - 10 && r.x >= 0 && r.x < innerWidth - 20;
  const links = [], spots = [], have = new Set();
  for (const a of document.querySelectorAll('a[href]')) {
    const t = (a.innerText || a.title || a.ariaLabel || '').replace(/\s+/g, ' ').trim();
    if (t.length < 3 || !/^https?:/.test(a.href) || have.has(a.href)) continue;
    have.add(a.href);
    const r = a.getBoundingClientRect();
    if (links.length < 45 && r.y > -50) links.push([t.slice(0, 110), a.href, seen(r) ? at(r) : null]);
  }
  for (const e of document.querySelectorAll('h1,h2,h3,h4,p,li,#video-title,td')) {
    const r = e.getBoundingClientRect();
    if (seen(r) && (e.innerText || '').trim().length > 12 && spots.length < 12) spots.push(at(r));
  }
  return JSON.stringify({title: document.title, url: location.href, links, spots,
    text: (document.body ? document.body.innerText : '').replace(/[ \t]+/g, ' ').replace(/\n\s*\n+/g, '\n'),
    more: document.documentElement.scrollHeight > scrollY + innerHeight + 50,
    middle: [Math.round((screenX + outerWidth / 2) * k), Math.round((screenY + outerHeight / 2) * k)]});
})()"""


def public(url):
    """The address if it is an ordinary public web page, else None: never files, this PC or the home network."""
    url = url.strip()
    if not re.match(r"[a-z][a-z0-9+.-]*:", url, re.I) or re.match(r"[\w.-]+:\d", url):
        url = "https://" + url
    try:
        p = urlparse(url)
        host = (p.hostname or "").rstrip(".").lower()
    except ValueError:
        return None
    if p.scheme not in ("http", "https") or p.username or "." not in host or host.endswith((".local", ".localhost", ".internal", ".lan", ".home")):
        return None
    try:
        ipaddress.ip_address(host)
        return None
    except ValueError:
        return None if re.search(r"(?:^|\.)(?:\d+|0x[0-9a-f]*)$", host) else url


def search_url(words):
    return "https://duckduckgo.com/?q=" + quote_plus(words)


def find_browser():
    """The user's own browser when it can be steered this way, else Chrome or Edge."""
    try:
        exe = default_browser()
        if os.path.basename(exe).lower() in CHROMIUM and os.path.exists(exe):
            return exe
    except (OSError, AttributeError):
        pass
    for base in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        for tail in (r"Google\Chrome\Application\chrome.exe", r"Microsoft\Edge\Application\msedge.exe"):
            p = Path(os.environ.get(base, "")) / tail
            if p.exists():
                return str(p)
    return None


def cells(n, x, y, w, h):
    """n places side by side: at most 3 in a row, because browsers refuse to be narrower than about 500."""
    cols = n if n <= 3 else 2 if n == 4 else 3
    rows = -(-n // cols)
    return [(x + i % cols * w // cols, y + i // cols * h // rows, w // cols, h // rows) for i in range(n)]


class Socket:
    """The little of WebSocket that is needed to talk to a browser on this PC."""
    def __init__(self, url):
        u = urlparse(url)
        self.s = socket.create_connection((u.hostname, u.port), 5)
        self.lock = threading.Lock()
        self.s.sendall((f"GET {u.path} HTTP/1.1\r\nHost: {u.netloc}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                        f"Sec-WebSocket-Key: {base64.b64encode(secrets.token_bytes(16)).decode()}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        self.f = self.s.makefile("rb")
        if b" 101 " not in self.f.readline():
            raise OSError("the browser refused the connection")
        while self.f.readline().strip():
            pass
        self.s.settimeout(None)

    def send(self, data, op=1):
        n, mask = len(data), secrets.token_bytes(4)
        head = bytes([0x80 | op]) + (bytes([0x80 | n]) if n < 126 else b"\xfe" + struct.pack(">H", n) if n < 65536 else b"\xff" + struct.pack(">Q", n))
        body = bytes(b ^ mask[i & 3] for i, b in enumerate(data))
        with self.lock:
            self.s.sendall(head + mask + body)

    def _exactly(self, n):
        data = self.f.read(n)
        if len(data) < n:
            raise OSError("the browser closed")
        return data

    def receive(self):
        """The next whole message."""
        out = b""
        while True:
            a, b = self._exactly(2)
            n = b & 127
            if n > 125:
                n = struct.unpack(">H" if n == 126 else ">Q", self._exactly(2 if n == 126 else 8))[0]
            data, op = self._exactly(n), a & 15
            if op == 8:
                raise OSError("the browser closed")
            if op == 9:
                self.send(data, 10)
            elif op in (0, 1, 2):
                out += data
                if a & 0x80:
                    return out

    def close(self):
        try:
            self.s.shutdown(socket.SHUT_RDWR)
        except OSError:
            pass
        self.s.close()


class Browser:
    """One browser process of our own, with a window for each helper."""
    def __init__(self):
        self.ws, self.lock, self.wait, self.n, self.pages = None, threading.RLock(), {}, 0, []

    def _connect(self):
        port = PROFILE / "DevToolsActivePort"
        number = int(port.read_text().split()[0])
        with build_opener(ProxyHandler({})).open(f"http://127.0.0.1:{number}/json/version", timeout=2) as r:
            self.ws = Socket(json.load(r)["webSocketDebuggerUrl"])
        threading.Thread(target=self._read, args=(self.ws,), daemon=True).start()

    def start(self):
        with self.lock:
            if self.ws:
                return
            PROFILE.mkdir(parents=True, exist_ok=True)
            try:
                return self._connect()               # still open from an earlier run
            except (OSError, ValueError, KeyError, IndexError):
                pass
            if not (exe := find_browser()):
                raise RuntimeError("I need Chrome, Edge or Brave for browser windows.")
            (PROFILE / "DevToolsActivePort").unlink(missing_ok=True)
            subprocess.Popen([exe, f"--user-data-dir={PROFILE}", "--remote-debugging-port=0", "--no-first-run", "--no-default-browser-check",
                              "--disable-sync", "--disable-extensions", "--mute-audio", "--disable-notifications", "--no-startup-window",
                              "--disable-backgrounding-occluded-windows", "--disable-renderer-backgrounding"])
            end = time.time() + 20
            while True:
                try:
                    self._connect()
                    break
                except (OSError, ValueError, KeyError, IndexError):
                    if time.time() > end:
                        raise RuntimeError("The browser did not start.") from None
                    time.sleep(0.15)
            self.call("Browser.setDownloadBehavior", behavior="deny")

    def _read(self, ws):
        try:
            while True:
                m = json.loads(ws.receive())
                if f := self.wait.pop(m.get("id"), None):
                    f.set_result(m)
        except (OSError, ValueError):
            pass
        with self.lock:
            if self.ws is ws:
                self.ws, self.pages = None, []
                left, self.wait = self.wait, {}
                for f in left.values():
                    f.set_result({"error": {"message": "the browser closed"}})

    def call(self, method, session=None, timeout=20, **params):
        f = Future()
        with self.lock:
            if not self.ws:
                raise RuntimeError("the browser closed")
            self.n += 1
            n, ws = self.n, self.ws
            self.wait[n] = f
        ws.send(json.dumps({"id": n, "method": method, "params": params, **({"sessionId": session} if session else {})}).encode())
        try:
            m = f.result(timeout)
        except TimeoutError:
            self.wait.pop(n, None)
            raise RuntimeError("the page did not answer") from None
        if "error" in m:
            raise RuntimeError(m["error"].get("message", "browser error"))
        return m["result"]

    def open(self):
        """A window to work in: one whose work is over, else a new one."""
        self.start()
        with self.lock:
            page = next((p for p in self.pages if not p.busy), None)
            if page:
                page.busy = True
        if page:
            try:
                page.js("1")
                return page
            except RuntimeError:                     # the user closed it
                self._drop(page)
                self.start()
        target = self.call("Target.createTarget", url="about:blank", newWindow=True, background=True)["targetId"]
        page = Page(self, target, self.call("Target.attachToTarget", targetId=target, flatten=True)["sessionId"])
        with self.lock:
            self.pages.append(page)
        return page

    def _drop(self, page):
        with self.lock:
            if page in self.pages:
                self.pages.remove(page)

    def trim(self, n):
        """Close windows from earlier work that n new helpers will not need."""
        with self.lock:
            idle = [p for p in self.pages if not p.busy][n:]
        for page in idle:
            self._drop(page)
            try:
                self.call("Target.closeTarget", targetId=page.target)
            except RuntimeError:
                pass

    def tile(self, area):
        """Put all the windows side by side. area: x, y, width, height."""
        with self.lock:
            pages = list(self.pages)
        for page, (x, y, w, h) in zip(pages, cells(len(pages), *area)):
            try:
                win = self.call("Browser.getWindowForTarget", targetId=page.target)["windowId"]
                self.call("Browser.setWindowBounds", windowId=win, bounds={"left": x, "top": y, "width": w, "height": h})
            except RuntimeError:                     # the user closed that window
                self._drop(page)

    def close(self):
        """Close our own windows, never the user's."""
        with self.lock:
            ws = self.ws
        if ws:
            try:
                self.call("Browser.close", timeout=3)
            except (RuntimeError, OSError):
                pass
            ws.close()


class Page:
    def __init__(self, browser, target, session):
        self.b, self.target, self.session, self.links = browser, target, session, []
        self.busy = True

    def js(self, code):
        r = self.b.call("Runtime.evaluate", self.session, expression=code, returnByValue=True)
        return r.get("result", {}).get("value")

    def go(self, url):
        if not (ok := public(url)):
            raise ValueError("only public web pages can be opened")
        r = self.b.call("Page.navigate", self.session, timeout=30, url=ok)
        if r.get("errorText"):
            raise ValueError(f"the page did not open ({r['errorText']})")
        self.settle()

    def settle(self, most=8):
        """Wait until the page has words and they have stopped growing."""
        end, last = time.time() + most, -1
        while time.time() < end:
            time.sleep(0.4)
            try:
                size = self.js("document.readyState === 'loading' || !document.body ? 0 : document.body.innerText.length") or 0
            except RuntimeError:
                size = 0                             # between two pages
            if size > 200 and size == last:
                return
            last = size

    def scroll(self):
        self.js("scrollBy({top: innerHeight * 0.85, behavior: 'smooth'})")
        time.sleep(1.2)

    def read(self):
        got = json.loads(self.js(READ) or "{}")
        self.links = got.get("links", [])
        return got
