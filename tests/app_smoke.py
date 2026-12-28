"""The whole app with Claude replaced by a stand-in: the mic button, overheard speech, the queue, Stop.
Opens the microphone for a second; nothing is sent. Run: python -m tests.app_smoke [nvidia]"""
import os
import sys
import time

from PySide6.QtWidgets import QApplication

import shauryafall.__main__ as m

qt = QApplication([])
m.Settings.put = lambda self, k, v: self.__setitem__(k, v)
m.App._warm_brain = m.App._warm = lambda self: None
app = m.App(qt, engine=sys.argv[1] if len(sys.argv) > 1 else "claude")
app.s.update(consent=True, speak=False, only_me=False)
sent = []
app.brain.send = sent.append


def spin(sec=0.3):
    end = time.time() + sec
    while time.time() < end:
        qt.processEvents()
        time.sleep(0.01)


spin(0.6)
app.pill.mic.emit()
spin(1.0)
opened = []
app._open_now = opened.append                    # do not really open anything
assert app.voice.hearing and app.pill.on and max(app.pill.levels) >= 0
assert app.arrow.stay and app.arrow.isVisible()
scr = app.arrow.screen().geometry()
assert scr.contains(app.arrow.pos_.toPoint()), (app.arrow.pos_, scr)   # on screen, even with the pill at the top
app.arrow.rest(0)
spin(0.2)
assert app.arrow.isVisible()                     # with the mic on it stays on screen
app.voice.unlisten()              # keep real room sound out of the rest of this check
app.voice.hearing = True
n = app.box.count
app._over("Thank you.")
app._over("Stop.")
app._over("Open YouTube and play a song")
app.run("Then open Notepad")
spin()
assert sent == [m.HEARD + "Open YouTube and play a song (already opened: youtube)", "Then open Notepad"], sent
assert opened == ["youtube"], opened
assert app.box.count == n + 1                      # overheard text is not shown yet
app._finished(sent[0], "DONE", False, 1)
spin()
assert app.box.count == n + 3 and app.pill.text != "Next task" and not app.box.isVisible()
app._finished(sent[1], "DONE", False, 0)
spin()
assert app.pill.state == "idle" and not app.box.isVisible()        # quiet, and ready again
app._finished("sum", "It is 564.", False, 0)
spin()
assert app.pill.text == "It is 564." and not app.box.isVisible()
said = []
app._say = said.append
app.s.put("speak", True)
app.voice.hearing = True
from shauryafall import away  # noqa: E402
k = app.box.count
app.server.chat = away.Chat("Asha", "x.exe")
app.chat("Asha")
spin()
assert app.chat_timer.isActive() and "Asha" in app.pill.text
app._finished(away.TASK.format(name="Asha"), "DONE", False, 0)
app.tell("Kal 5 baje library.")
spin()
assert said == ["Kal 5 baje library."] and app.box.count == k      # spoken, and not kept in the chat panel
app._over("Stop.")
spin()
assert app.server.chat is None and not app.chat_timer.isActive()   # one word ends it
app._finished("x", "I could not find it.", True, 0)
spin()
assert app.pill.text == "Should I refresh myself?" and not app.box.isVisible()      # offered after a failure
did, app.brain.reset = [], lambda: did.append("reset")
app._answer(True)
spin()
assert did == ["reset"] and app.pill.text.startswith("Refreshed"), (did, app.pill.text)
n += 2
app.s["show_chat"] = True
app.pill.clicked.emit()
assert app.box.isVisible()
app._chat_onoff()
app.pill.clicked.emit()
assert not app.box.isVisible() and not app.s["show_chat"]          # hidden means hidden
app.pill.set("idle")
if app.engine == "claude":
    app._choose("model", "claude-opus-4-7")
    app._choose("effort", "xhigh")
    app._fill_menu()
    subs = {a.text(): a.menu() for a in app.menu.actions() if a.menu()}
    assert list(subs) == ["Cursors: multi", "Claude model: Opus 4.7", "Effort: Extra high"], list(subs)
    assert app.pill.text == "Opus 4.7, extra high effort", app.pill.text
app._finished(m.HEARD + "blah", "IGNORE", False, 0)
spin()
assert app.box.count == n + 4 and app.pill.state == "idle"
app.brain.busy = True
app._over("ruk jao")
assert app.stop_flag.is_set() and app.pill.text == "Stopped"
app.brain.busy = False
app.stop_flag.clear()
app.engine, app.s["model"] = "claude", "claude-opus-5-6"       # teams are Claude only
import threading  # noqa: E402
gate = threading.Event()


class Fake:
    def __init__(self, settings, show):
        self.show, self.stopped = show, threading.Event()

    def run(self, request):
        self.show(1, "searching the web")
        gate.wait(5)
        return __import__("pathlib").Path("Deck.pptx")

    def stop(self):
        self.stopped.set()


m.Team = Fake
app.run("make a ppt on rivers")
spin()
assert len(app.crew) == len(m.WORKERS) and all(a.isVisible() for a in app.crew)
assert app.crew[1].label == "Researcher 1 · searching the web"
assert len({a.colour.name() for a in app.crew}) == len(app.crew)        # each its own colour
app.crew[0].screen().grabWindow(0)
gate.set()
spin()
assert not app.crew and app.pill.text == "Deck ready: Deck.pptx", app.pill.text
gate.clear()
app.run("research on oceans")
team = app.team
app._over("stop stop")
spin()
assert team.stopped.is_set() and not app.crew and app.team is None
app.stop_flag.clear()
gate.clear()


class FakeSplit(Fake):
    def __init__(self, settings, show, jobs):
        super().__init__(settings, show)
        self.crew = [(j["name"], c) for j, (_, c) in zip(jobs, m.WORKERS)]

    def run(self, request):
        super().run(request)
        return "all parts"


m.Split = FakeSplit
app.s["model"] = "claude-opus-5-6"
parts = [{"name": f"Part {i}", "task": "x"} for i in range(4)]
got = app.split("compare", parts)                 # the way a running task asks for helpers
spin()
assert len(app.crew) == 4 and app.crew[1].label == "Part 1 · searching the web"
gate.set()
spin()
assert got.result(1) == "all parts" and not app.crew
gate.clear()
app.s["cursors"] = "single"
got = app.split("compare", parts)
spin()
assert len(app.crew) == 1
app.halt()
gate.set()
spin()
assert not app.crew and app.team is None
app.stop_flag.clear()
for words, yes in (("हाँ भाई, कर दो", True), ("नहीं मत करो", False)):       # permission by voice, with "only my voice" off
    f = app.ask("Send it", "send a message", "")
    spin()
    assert app.asking
    app._part(words)
    app._over(words)
    assert f.result(1) is yes and not app.asking
before = list(sent)
app._over("mic band kar lo")
assert app.asleep and app.voice.hearing and not app.pill.on
app._part("open YouTube and play a song")
app._over("open YouTube and play a song")
spin()
assert sent == before and app.asleep              # asleep: nothing is acted on or sent
app._over("open your mic")
assert not app.asleep and app.pill.on
app._over("play a song on my phone")
spin()
assert len(sent) == len(before) + 1
m.customize.source = lambda: "here"
wishes, app.custom.ask = [], lambda t: wishes.append(t)
before = list(sent)
app._over("customize on karo")
assert app.customizing and "Customize is on. What should I change?" in app.pill.text
app._part("make your arrow blue and open YouTube")
app._over("make your arrow blue")
spin()
assert wishes == ["make your arrow blue"] and sent == before       # a wish, not an order for the PC
app.s_custom.emit("other", "play a song")
spin()
assert sent[-1] == "play a song" and app.customizing
app._over("कस्टमाइज बंद करो")
assert not app.customizing
app.pill.mic.emit()
assert not app.voice.hearing and not app.pill.on
spin(0.2)
assert not app.arrow.isVisible()
app.quit()

print("PASS", flush=True)
os._exit(0)
