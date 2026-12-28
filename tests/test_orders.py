"""Requests reach Claude at once; other talk near the microphone waits; a request is never dropped in silence."""
import types

import numpy as np
import pytest

from shauryafall import quick
from shauryafall.__main__ import NUDGE, App
from shauryafall.brain import HEARD
from shauryafall.voice import Voice


@pytest.mark.parametrize("text", ["रवि को मैसेज करो कि मैं सोने जा रहा हूँ", "WhatsApp खोलो", "open the calculator", "ye band karo",
                                  "कल का weather क्या है", "scroll down", "याद रख कल exam है"])
def test_orders(text):
    assert quick.order(text)


@pytest.mark.parametrize("text", ["the weather was nice yesterday", "हाँ भाई ठीक है", "मैं घर पर था", "hmm okay"])
def test_talk(text):
    assert not quick.order(text)


def app(busy=False, only_me=True):
    a = types.SimpleNamespace(engine="nvidia", opened=[], aside=[], asked_at=0.0, ignored=0, nudged=True, runs=[], s={"only_me": only_me, "speak": False},
                              brain=types.SimpleNamespace(busy=busy), server=types.SimpleNamespace(chat=None))
    a.run = lambda text, heard=False: a.runs.append(text)
    a.say = lambda text: App._hand_over(a, text)
    return a


def test_talk_is_held_and_orders_are_not():
    a = app()
    a.say("मैं घर पर था")
    assert not a.runs
    a.say("WhatsApp खोलो")
    a.say("कल मिलते हैं")                      # follows an order, so it may be the message
    assert a.runs == ["WhatsApp खोलो", "कल मिलते हैं"]


def test_held_talk_goes_in_one_piece():
    a = app()
    for _ in range(34):
        a.say("the weather was nice yesterday for all of us")
    assert len(a.runs) == 1 and not a.aside


def test_language_is_hindi_or_english():
    v = Voice({"language": None}, lambda _: None)
    v.model = types.SimpleNamespace(detect_language=lambda a: ("pt", 0.6, [("pt", 0.6), ("hi", 0.2), ("en", 0.1)]))
    assert v._language(np.zeros(16000, "float32")) == "hi"
    v.model.detect_language = lambda a: ("id", 0.6, [("id", 0.6), ("hi", 0.1), ("en", 0.2)])
    assert v._language(np.zeros(16000, "float32")) == "en"


def done(reply, steps, only_me=True, nudged=False):
    a = app(only_me=only_me)
    a.nudged, a.brain.steps, a.talking = nudged, steps, True
    a.log = []
    a.box = types.SimpleNamespace(add=lambda *_: None)
    App._done(a, HEARD + "message him that I am late", reply, False, 0)
    return a.runs


def test_a_request_is_asked_about_once_when_nothing_was_done(monkeypatch):
    monkeypatch.setattr("shauryafall.__main__.is_private", lambda *_: False)
    assert done("DONE", 0) == [NUDGE] and done("IGNORE", 0) == [NUDGE]
    assert done("IGNORE", 0, only_me=False) == [NUDGE]
    for runs in (done("DONE", 2), done("DONE", 0, nudged=True), done("What should I write?", 0)):
        assert runs == []


def test_talk_nearby_soon_costs_nothing():
    a = app()
    a.ignored = 2                               # two things in a row were not for the PC
    a.say("yaar mujhe kya pata how they make all of that in one day there")
    assert not a.runs
    for order in ("WhatsApp खोलो", "what is the time", "अरे सुनो भाई मुझे ना अभी एक चीज़ चाहिए तो YouTube खोल के गाना चला"):
        a.asked_at = 0.0
        a.say(order)
        assert a.runs.pop() == order


def test_ignored_talk_closes_the_door_and_an_order_opens_it():
    a = app()
    a.nudged, a.brain.steps, a.talking, a.asked_at, a.log = True, 0, True, 9e9, []
    a.box = types.SimpleNamespace(add=lambda *_: None)
    App._done(a, HEARD + "how was it", "IGNORE", False, 0)
    assert a.ignored == 1 and a.asked_at == 0.0 and not a.log
