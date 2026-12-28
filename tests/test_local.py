"""The local engine, without LM Studio: which model is picked, and what is started."""
import asyncio

import pytest

from shauryafall import local
from shauryafall.nvidia import ApiError


def model(key, size, vision=True, tools=True, kind="llm"):
    return {"type": kind, "modelKey": key, "sizeBytes": size, "vision": vision, "trainedForToolUse": tools}


ALL = [model("big", 9), model("small", 5), model("blind", 1, vision=False), model("words", 1, tools=False),
       model("embed", 1, kind="embedding")]


def test_picks_the_smallest_that_can_see_and_use_tools():
    assert local.pick(ALL) == "small"
    assert local.pick(ALL, "big") == "big"
    for wanted in ("blind", "gone"):
        with pytest.raises(ApiError):
            local.pick(ALL, wanted)
    with pytest.raises(ApiError):
        local.pick([])


@pytest.mark.parametrize("loaded", [False, True])
def test_starts_and_frees_only_its_own_model(monkeypatch, loaded):
    ran = []
    monkeypatch.setattr(local, "lms", lambda *a, **k: ran.append(a[:2]))
    monkeypatch.setattr(local, "listed", lambda what: ([{"identifier": local.NAME}] if loaded else []) if what == "ps" else ALL)
    b = local.LocalBrain(None, {}, print, print)
    b.start_model()
    b.close()
    started = [("server", "start")]
    assert ran == (started if loaded else started + [("load", "small"), ("unload", local.NAME)])


def test_refuses_to_click_by_position():
    b = local.LocalBrain(None, {}, print, print)
    note, picture = asyncio.run(b._use({"name": "click", "arguments": '{"what": "Send", "x": 5, "y": 9}'}))
    assert b.failed and "element id" in note and picture is None
