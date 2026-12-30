"""web_search (maxedcode/tools/web.py) and its setting.

How it searches: the engine picked in the settings first (settings.json "web_search", the window's Settings ->
General; unset: auto), then the usual chain auto -> Yahoo -> Bing, until one engine finds something with a real
address. An engine that refuses or finds nothing never ends the search while another one is left.

The engines are a stand-in here; one live test asks the real ones when MAXEDCODE_LIVE_SEARCH=1.
"""
import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

_HOME = tempfile.TemporaryDirectory(prefix="maxedcode-search-tests-")
os.environ["AGENT_HOME"] = _HOME.name

from maxedcode.settings import appsettings, config            # noqa: E402
from maxedcode.tools import web                      # noqa: E402

GOOD = [{"title": "Electron", "href": "https://www.electronjs.org/", "body": "Build cross-platform apps"}]


class FakeEngines:
    """Stands in for ddgs.DDGS: each engine answers from `answers` (a list of results or an exception to raise);
    an engine not named there says what ddgs says when nothing is found."""

    def __init__(self, answers):
        self.answers = answers
        self.asked = []            # (engine, query, max_results) in the order they were asked

    def __call__(self):
        return self

    def text(self, query, max_results=None, backend=None):
        self.asked.append((backend, query, max_results))
        answer = self.answers.get(backend, RuntimeError("No results found."))
        if isinstance(answer, Exception):
            raise answer
        return answer


def search(answers, picked=None, query="electron windows arm64"):
    """Runs web.search with stand-in engines and the given setting -> (text for the model, engines asked)."""
    engines = FakeEngines(answers)
    settings = {"web_search": picked} if picked else {}
    with patch.object(web, "DDGS", engines), patch.object(web, "SETTINGS", settings):
        text = asyncio.run(web.search(query))
    return text, [engine for engine, _, _ in engines.asked], engines


class EngineOrderTests(unittest.TestCase):
    def test_the_choice_in_the_settings_starts_with_auto(self):
        self.assertEqual(config.WEB_SEARCH_ENGINES[:5], ("auto", "yahoo", "bing", "duckduckgo", "google"))
        self.assertEqual(len(set(config.WEB_SEARCH_ENGINES)), len(config.WEB_SEARCH_ENGINES))

    def test_auto_is_the_usual_chain(self):
        self.assertEqual(web.USUAL_ENGINES, ("auto", "yahoo", "bing"))
        self.assertEqual(web.engines_in_order(), ["auto", "yahoo", "bing"])
        self.assertEqual(web.engines_in_order("auto"), ["auto", "yahoo", "bing"])

    def test_a_picked_engine_comes_first_and_is_never_asked_twice(self):
        for engine in config.WEB_SEARCH_ENGINES:
            order = web.engines_in_order(engine)
            self.assertEqual(order[0], engine)
            self.assertEqual(len(order), len(set(order)), order)
            self.assertEqual(order[1:], [e for e in web.USUAL_ENGINES if e != engine])    # then the usual chain
            self.assertTrue(set(web.USUAL_ENGINES) <= set(order))
        self.assertEqual(web.engines_in_order("bing"), ["bing", "auto", "yahoo"])
        self.assertEqual(web.engines_in_order("google"), ["google", "auto", "yahoo", "bing"])

    def test_an_unknown_or_empty_choice_is_auto(self):
        for picked in (None, "", "altavista", "AUTO ", 42):
            self.assertEqual(web.engines_in_order(picked), ["auto", "yahoo", "bing"], picked)


class ResultTests(unittest.TestCase):
    def test_only_results_with_a_real_address_count(self):
        results = [{"href": "https://a.org/"}, {"href": "http://b.org/x"}, {"href": "/go/v1/abc"}, {"href": ""},
                   {"title": "no address at all"}, {"href": None}]
        self.assertEqual(web.with_address(results), [{"href": "https://a.org/"}, {"href": "http://b.org/x"}])
        self.assertEqual(web.with_address(None), [])
        self.assertEqual(web.with_address([]), [])

    def test_each_result_is_title_address_and_text(self):
        two = GOOD + [{"title": "Docs", "href": "https://www.electronjs.org/docs", "body": "Read me"}]
        text, asked, _ = search({"auto": two})
        self.assertEqual(asked, ["auto"])
        self.assertEqual(text, "Electron\nhttps://www.electronjs.org/\nBuild cross-platform apps\n\n"
                               "Docs\nhttps://www.electronjs.org/docs\nRead me")

    def test_the_query_and_six_results_are_asked_for(self):
        _, _, engines = search({"auto": GOOD}, query="ollama context length")
        self.assertEqual(engines.asked, [("auto", "ollama context length", 6)])

    def test_a_long_answer_is_clipped(self):
        many = [{"title": f"t{i}", "href": f"https://e.org/{i}", "body": "x" * 5000} for i in range(6)]
        text, _, _ = search({"auto": many})
        self.assertLess(len(text), 6 * 5000)


class FallbackTests(unittest.TestCase):
    def test_the_first_engine_that_finds_something_answers(self):
        self.assertEqual(search({"auto": GOOD})[1], ["auto"])
        self.assertEqual(search({"yahoo": GOOD})[1], ["auto", "yahoo"])
        text, asked, _ = search({"bing": GOOD})
        self.assertEqual(asked, ["auto", "yahoo", "bing"])
        self.assertIn("https://www.electronjs.org/", text)

    def test_a_refusing_engine_does_not_end_the_search(self):
        for refusal in (RuntimeError("202 Ratelimit"), TimeoutError("timed out"), ConnectionError("reset"),
                        ValueError("bad page")):
            text, asked, _ = search({"auto": refusal, "yahoo": GOOD})
            self.assertEqual(asked, ["auto", "yahoo"], refusal)
            self.assertIn("Electron", text)

    def test_an_empty_answer_or_only_redirects_go_on_to_the_next_engine(self):
        for empty in ([], None, [{"title": "r", "href": "/go/v1/abc", "body": "redirect"}]):
            text, asked, _ = search({"auto": empty, "yahoo": GOOD})
            self.assertEqual(asked, ["auto", "yahoo"], empty)
            self.assertNotIn("/go/v1/", text)

    def test_the_picked_engine_answers_when_it_can(self):
        text, asked, _ = search({"google": GOOD, "auto": [{"title": "other", "href": "https://o.org", "body": ""}]},
                                picked="google")
        self.assertEqual(asked, ["google"])
        self.assertIn("electronjs.org", text)

    def test_when_the_picked_engine_fails_the_usual_chain_takes_over(self):
        text, asked, _ = search({"duckduckgo": RuntimeError("202 Ratelimit"), "yahoo": GOOD}, picked="duckduckgo")
        self.assertEqual(asked, ["duckduckgo", "auto", "yahoo"])
        self.assertIn("Electron", text)


class WhenNothingAnswersTests(unittest.TestCase):
    def test_nothing_found_anywhere(self):
        text, asked, _ = search({})
        self.assertEqual(asked, ["auto", "yahoo", "bing"])
        self.assertTrue(text.startswith("Nothing found for: electron windows arm64."), text)
        self.assertIn("fetch_url", text)                    # the model is told what to do next

    def test_a_real_error_at_the_end_is_one_clear_line(self):
        text, _, _ = search({"bing": TimeoutError("timed out")})
        self.assertTrue(text.startswith("Error: web search failed (TimeoutError: timed out)."), text)
        self.assertIn("fetch_url", text)
        self.assertNotIn("Traceback", text)

    def test_a_long_error_is_cut(self):
        text, _, _ = search({"bing": RuntimeError("x" * 5000)})
        self.assertLess(len(text), 600)

    def test_without_the_ddgs_library(self):
        with patch.object(web, "DDGS", None):
            text = asyncio.run(web.search("anything"))
        self.assertTrue(text.startswith("Error: web search is unavailable"))
        self.assertIn("pip install ddgs", text)


class SettingTests(unittest.TestCase):
    """The window's Settings -> General -> Web search writes general.json "web_search" (appsettings.py)."""

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        folder = Path(self.dir.name)
        self.user, self.file = folder / "settings.json", folder / "general.json"
        self.patches = [patch.object(appsettings, "USER_SETTINGS", self.user),
                        patch.object(appsettings, "CONFIG_FILE", folder / "connection.json"),
                        patch.object(appsettings, "RECENT_FILE", folder / "recent_servers.json"),
                        patch.object(appsettings.configs, "DIR", folder)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        self.dir.cleanup()

    def saved(self):
        return json.loads(self.file.read_text(encoding="utf-8")) if self.file.exists() else {}

    def test_only_known_engines_are_accepted(self):
        check = appsettings.FIELDS["web_search"][1]
        self.assertEqual(appsettings.FIELDS["web_search"][0], "general")
        self.assertEqual(check(" Google "), "google")
        for bad in ("altavista", "auto,bing", "rm -rf /"):
            with self.assertRaises(ValueError):
                check(bad)

    def test_a_choice_is_saved_and_auto_clears_it(self):
        self.file.write_text(json.dumps({"font_size": 16}), encoding="utf-8")
        appsettings.apply({"web_search": "duckduckgo"})
        self.assertEqual((self.saved()["web_search"], self.saved()["font_size"]), ("duckduckgo", 16))     # nothing else touched
        appsettings.apply({"web_search": None})          # the page sends null for Auto
        self.assertEqual((self.saved()["web_search"], self.saved()["font_size"]), ("auto", 16))      # the default is written

    def test_a_bad_choice_writes_nothing(self):
        with self.assertRaises(ValueError):
            appsettings.apply({"web_search": "altavista"})
        self.assertEqual(self.saved(), {})

    def test_the_window_gets_the_list_and_the_current_choice(self):
        with patch.object(appsettings, "server_models", return_value=[]):
            got = appsettings.get()
        self.assertEqual(got["search_engines"], list(config.WEB_SEARCH_ENGINES))
        self.assertEqual(got["values"]["web_search"], "auto")
        self.assertEqual(got["effective"]["web_search"], "auto")
        appsettings.apply({"web_search": "bing"})
        with patch.object(appsettings, "server_models", return_value=[]):
            got = appsettings.get()
        self.assertEqual((got["values"]["web_search"], got["effective"]["web_search"]), ("bing", "bing"))

    def test_every_engine_in_the_list_has_a_name_in_the_window(self):
        from maxedcode.settings import texts
        for engine in config.WEB_SEARCH_ENGINES:
            for lang in ("en", "ru"):
                self.assertNotEqual(texts.text(f"searchEngine_{engine}", lang), f"searchEngine_{engine}", (engine, lang))


@unittest.skipUnless(os.environ.get("MAXEDCODE_LIVE_SEARCH") == "1", "asks real search engines: MAXEDCODE_LIVE_SEARCH=1")
class LiveSearchTests(unittest.TestCase):
    def test_a_real_search_finds_something(self):
        text = asyncio.run(web.search("python asyncio documentation"))
        self.assertNotIn("Error:", text)
        self.assertIn("https://", text)


if __name__ == "__main__":
    unittest.main()
