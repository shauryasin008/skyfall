"""Team mode's rules, without calling Claude or PowerPoint."""
import pytest

from shauryafall import team


@pytest.mark.parametrize("t", ["make a ppt on solar energy", "Create a presentation about tigers", "सोलर एनर्जी पर पीपीटी बनाओ",
                               "research on electric cars", "black holes par research karo", "team mode: moon"])
def test_team_orders(t):
    assert team.wants(t)


@pytest.mark.parametrize("t", ["open PowerPoint", "open the research folder", "make a folder", "slide down", "next slide"])
def test_other_orders(t):
    assert not team.wants(t)


def test_reads_json_and_colours():
    assert team.read_json('Sure:\n```json\n{"a": [1]}\n```') == {"a": [1]}
    assert team.read_json('[not] ["x"]') == ["x"]
    assert team.bgr("#102030", "#000000") == 0x302010 and team.bgr("red", "#0000FF") == 0xFF0000


def test_split_runs_side_by_side_or_one_by_one(monkeypatch):
    import threading
    import time
    monkeypatch.setattr(team, "find_claude", lambda: "claude")
    jobs = [{"name": f"p{i}", "task": str(i)} for i in range(5)]
    for mode, most in (("multi", 5), ("single", 1)):
        now, peak, lock = [0], [0], threading.Lock()

        def look_up(self, n, role, task):
            with lock:
                now[0] += 1
                peak[0] = max(peak[0], now[0])
            time.sleep(0.1)
            with lock:
                now[0] -= 1
            if n == 2:
                raise RuntimeError("no net")
            return f"r{n}"
        monkeypatch.setattr(team.Split, "look_up", look_up)
        s = team.Split({"cursors": mode}, lambda *_: None, jobs)
        out = s.run("w")
        assert peak[0] == most and "r0" in out and "r4" in out and "part failed" in out
        assert len({c for _, c in s.crew}) == 5


def test_multi_needs_a_strong_model():
    from shauryafall.models import multi
    assert multi({"cursors": "multi", "model": "claude-opus-5-6"}) and not multi({"cursors": "multi", "model": "claude-sonnet-5-6"})
    assert not multi({"cursors": "single", "model": "claude-opus-5-6"})


def test_helper_tools_hand_back_their_results(monkeypatch):
    import asyncio
    import threading
    import types
    from concurrent.futures import Future

    from shauryafall import server
    from shauryafall.control import Control
    monkeypatch.setattr(server, "is_private", lambda *_: False)
    asked = []

    def reply(*args):
        asked.append(args)
        f = Future()
        f.set_result("all parts")
        return f
    s = {"engine": "claude", "mode": "do"}
    srv = server.Server(Control(threading.Event()), types.SimpleNamespace(split=reply, team_job=reply), s)

    def call(name, **kw):
        return str(asyncio.run(srv.mcp.call_tool(name, kw)))
    jobs = [{"name": "a", "task": "x"}, {"name": "b", "task": "y"}]
    assert "all parts" in call("split", work="w", jobs=jobs, wait=True)
    assert "Started" in call("make_deck", request="tigers") and "Started" in call("edit_video", request="trim it")
    assert [a[0] for a in asked] == ["w", "deck", "video"]
    names = {t.name for t in asyncio.run(server.Server(Control(threading.Event()), None, {"engine": "nvidia"}).mcp.list_tools())}
    assert "split" not in names and "click" in names


def test_helpers_join_a_team_at_work():
    s = team.Split({"cursors": "multi"}, lambda *_: None, [{"name": "a", "task": "x"}])
    assert list(s.add([{"name": "b", "task": "y", "browser": False}] * 12)) == list(range(1, 10))
    assert len(s.crew) == len({c for _, c in s.crew}) == 10 and s.jobs[0][2] and not s.jobs[1][2]
