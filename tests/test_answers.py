"""Spoken answers to "Shall I go ahead?"."""
import pytest

from shauryafall import quick


@pytest.mark.parametrize("t", ["yes", "Okay.", "ok", "go for it", "Go ahead!", "कर दो", "हाँ", "करो", "हाँ, करो।", "haan kar do"])
def test_yes(t):
    assert quick.YES.fullmatch(t) and not quick.NO.fullmatch(t)


@pytest.mark.parametrize("t", ["no", "No, don't.", "नहीं", "नहीं मत करो", "मत करो", "रहने दो", "cancel"])
def test_no(t):
    assert quick.NO.fullmatch(t) and not quick.YES.fullmatch(t)


@pytest.mark.parametrize("t", ["okay so open YouTube", "नहीं करो", "कर दो उसको मैसेज", "no problem", ""])
def test_neither(t):
    assert not quick.YES.fullmatch(t) and not quick.NO.fullmatch(t)


@pytest.mark.parametrize("t,want", [("हाँ", True), ("हाँ भाई कर दो", True), ("यस", True), ("Haan ji.", True), ("ठीक है", True), ("allow कर दो", True),
                                    ("yes please", True), ("ok bro", True), ("नहीं", False), ("allow मत करो", False), ("don't allow it", False),
                                    ("हाँ नहीं", False), ("no", False), ("भाई", None), ("open YouTube", None), ("", None),
                                    ("yes I was telling him that we go there", None)])
def test_answer(t, want):
    assert quick.answer(t) is want


@pytest.mark.parametrize("t,want", [("turn off your mic", "off"), ("Mic band kar lo.", "off"), ("अपना माइक बंद कर लो", "off"), ("mic off", "off"),
                                    ("mic बंद कर दो", "off"), ("open your mic", "on"), ("mic khol lo", "on"), ("माइक खोल लो", "on"),
                                    ("turn on your mic", "on"), ("Sky Fall, माइक ऑन करो", "on"), ("mic band mat karo", None),
                                    ("open mic settings", None), ("buy a mic on Amazon", None), ("बंद करो", None)])
def test_mic(t, want):
    assert quick.mic(t) == want
