"""Extra effort levels: server-advertised ones (xhigh, max, ...) are kept, sent and offered.

Covers: config.detect_server_efforts with a mocked servers.advertised_efforts, wire_effort passing
unknown levels through unchanged, think_budget giving them the deep cap, and the webapp's
effort_list() keeping the built-ins even offline.
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from maxedcode.models import servers  # noqa: E402
from maxedcode.settings import config  # noqa: E402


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


def _detect(advertised, base="http://fake:1/v1"):
    """detect_server_efforts() with the server faked AND BASE_URL switched, so server_efforts() (and
    wire_effort's deep level) sees the same list. Returns a check() the test runs INSIDE the faked setup
    (the lists are restored afterwards)."""
    original = servers.advertised_efforts
    servers.advertised_efforts = lambda *a, **k: advertised
    saved = (config.SERVER_EFFORTS, config._EFFORTS_FOR, config.BASE_URL)
    saved_announced = config._ANNOUNCED
    config.BASE_URL = base
    config.detect_server_efforts()

    def check(fn):
        try:
            fn()
        finally:
            servers.advertised_efforts = original
            config.SERVER_EFFORTS, config._EFFORTS_FOR, config.BASE_URL = saved
            config._ANNOUNCED = saved_announced

    return check


def test_xhigh_offered():
    levels = _detect_with(["low", "medium", "high", "xhigh"])
    assert "xhigh" in levels and "ultra" in levels   # ultra added because the server has a deep level
    assert levels.index("medium") < levels.index("high") < levels.index("xhigh") < levels.index("ultra")


def test_max_only_no_medium():
    levels = _detect_with(["none", "high", "max"])
    assert "max" in levels and "medium" not in levels      # a server without medium keeps none-medium
    assert "ultra" in levels                               # a deep level exists, so ultra is offered


def test_nothing_advertised_offers_no_guess():
    # xhigh and max are offered only when the model has them
    assert _detect_with(None) == ["off", "low", "medium", "high", "ultra"]


def test_deep_levels_after_ultra_only():
    # xhigh/max always sit between high and ultra, in this order, however the server lists them
    levels = _detect_with(["max", "medium", "low", "xhigh", "high"])
    assert levels.index("high") < levels.index("xhigh") < levels.index("max") < levels.index("ultra")


def test_wire_effort_passthrough():
    assert config.wire_effort("xhigh") == "xhigh"
    assert config.wire_effort("max") == "max"
    assert config.wire_effort("off") == "none"


def test_ultra_uses_deepest_level():
    # ultra is the deepest position: it reasons at the server's deepest advertised level, not always "high"
    _detect(["none", "low", "medium", "high", "max"], base="http://fake-max:1/v1")(
        lambda: _check("ultra", "max"))
    _detect(["none", "low", "medium", "high", "xhigh", "max"], base="http://fake-both:1/v1")(
        lambda: _check("ultra", "max"))
    _detect(["none", "low", "medium", "high"], base="http://fake-high:1/v1")(
        lambda: _check("ultra", "high"))
    _detect(["none", "low", "medium", "high", "xhigh"], base="http://fake-xhigh:1/v1")(
        lambda: _check("ultra", "xhigh"))
    # nothing advertised: the built-in list is only a guess for the menu; the wire level stays empty so
    # the server itself decides (a guessed "max" may be a level the model cannot do)
    _detect(None, base="http://fake-none:1/v1")(lambda: _check("ultra", ""))


def _check(level, want):
    got = config.wire_effort(level)
    assert got == want, f"wire_effort({level!r}) = {got!r}, want {want!r} (levels: {config.server_efforts()})"


def test_think_budget_deep_cap():
    # xhigh/max must get the same (deep) budget as high, not fall through to medium's small cap
    with mock.patch.object(config, "THINK_LIMITS", True):
        assert config.think_budget(0, "xhigh") == config.think_budget(0, "high")
        assert config.think_budget(0, "max") == config.think_budget(0, "high")
        assert config.think_budget(0, "xhigh") >= config.think_budget(0, "medium")
        assert config.think_budget(0, "low") < config.think_budget(0, "medium")   # low stays below medium


def test_webapp_effort_list_offline():
    from maxedcode.webapp import server as webapp_server
    webapp_server.EFFORTS_CACHE["at"] = 0.0
    webapp_server.EFFORTS_CACHE["list"] = []
    levels = webapp_server.effort_list()   # offline: no server answers; built-ins must still be there
    for e in ("off", "low", "medium", "high", "ultra"):
        assert e in levels


def load_tests(loader, tests, pattern):
    """run_all_tests.py runs unittest, which does not see plain functions."""
    return unittest.TestSuite(unittest.FunctionTestCase(fn) for name, fn in sorted(globals().items()) if name.startswith("test_"))


if __name__ == "__main__":
    os.environ["MAXEDCODE_OFFLINE"] = "1"
    for name, fn in sorted(list(globals().items())):
        if name.startswith("test_"):
            fn()
            print(name, "ok")