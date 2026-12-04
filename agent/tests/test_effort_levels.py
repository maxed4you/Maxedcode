"""Extra effort levels: server-advertised ones (xhigh, max, ...) are kept, sent and offered.

Covers: config.detect_server_efforts with a mocked servers.advertised_efforts, wire_effort passing
unknown levels through unchanged, think_budget giving them the deep cap, and the webapp's
effort_list() keeping the built-ins even offline.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from maxedcode import config, servers  # noqa: E402


def _detect_with(advertised):
    """config.detect_server_efforts() with servers.advertised_efforts faked; returns the levels found."""
    original = servers.advertised_efforts
    servers.advertised_efforts = lambda *a, **k: advertised
    saved = (config.SERVER_EFFORTS, config._EFFORTS_FOR, config.BASE_URL)
    try:
        return config.detect_server_efforts()
    finally:
        servers.advertised_efforts = original
        config.SERVER_EFFORTS, config._EFFORTS_FOR, config.BASE_URL = saved


def test_xhigh_offered():
    levels = _detect_with(["low", "medium", "high", "xhigh"])
    assert "xhigh" in levels and "ultra" in levels   # ultra added because the server has a deep level
    assert levels.index("medium") < levels.index("high") < levels.index("xhigh")


def test_max_only_no_medium():
    levels = _detect_with(["none", "high", "max"])
    assert "max" in levels and "medium" not in levels      # a server without medium keeps none-medium
    assert "ultra" in levels                               # a deep level exists, so ultra is offered


def test_no_advertised_keeps_five():
    levels = _detect_with(None)
    assert levels == ["off", "low", "medium", "high", "ultra"]


def test_wire_effort_passthrough():
    assert config.wire_effort("xhigh") == "xhigh"
    assert config.wire_effort("max") == "max"
    assert config.wire_effort("off") == "none"
    assert config.wire_effort("ultra") == "high"


def test_think_budget_deep_cap():
    # xhigh/max must get the same (deep) budget as high, not fall through to medium
    assert config.think_budget(0, "xhigh") == config.think_budget(0, "high")
    assert config.think_budget(0, "max") == config.think_budget(0, "high")
    assert config.think_budget(0, "xhigh") > config.think_budget(0, "medium")


def test_webapp_effort_list_offline():
    from maxedcode.webapp import server as webapp_server
    webapp_server.EFFORTS_CACHE["at"] = 0.0
    webapp_server.EFFORTS_CACHE["list"] = []
    levels = webapp_server.effort_list()   # offline: no server answers; built-ins must still be there
    for e in ("off", "low", "medium", "high", "ultra"):
        assert e in levels


if __name__ == "__main__":
    os.environ["MAXEDCODE_OFFLINE"] = "1"
    for name, fn in sorted(list(globals().items())):
        if name.startswith("test_"):
            fn()
            print(name, "ok")