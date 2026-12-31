"""web_search (maxedcode/tools/web.py) and its setting.

How it searches: the engine picked in the settings alone first (settings.json "web_search", the window's Settings -> General;
unset: none), then Yahoo, Bing and Google at once, their results merged, then ddgs's own mix. The top pages are read and the
passages that answer the query go into the result. An engine that refuses or finds nothing never ends the search while another is left.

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

web.WORKING = None            # every engine works here, whichever ones the installed ddgs has switched off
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


def search(answers, picked=None, query="electron windows arm64", pages=None):
    """Runs web.search with stand-in engines and the given setting -> (text for the model, engines asked)."""
    engines = FakeEngines(answers)
    settings = {"web_search": picked} if picked else {}
    pages = pages or {}
    with patch.object(web, "DDGS", engines), patch.object(web, "SETTINGS", settings), patch.object(web, "PAGES", {}), \
            patch.object(web, "_get", lambda u, timeout=None, key=None: pages.get(u, "Error: fetch failed: HTTPError: HTTP Error 404")):
        text = asyncio.run(web.search(query))
    return text, [engine for engine, _, _ in engines.asked], engines


class EngineOrderTests(unittest.TestCase):
    def test_the_choice_in_the_settings_starts_with_auto(self):
        self.assertEqual(config.WEB_SEARCH_ENGINES[:5], ("auto", "yahoo", "bing", "duckduckgo", "google"))
        self.assertEqual(len(set(config.WEB_SEARCH_ENGINES)), len(config.WEB_SEARCH_ENGINES))

    def test_without_a_choice_the_usual_engines_are_asked_together(self):
        for picked in (None, "", "auto", "altavista", "AUTO ", 42):
            self.assertEqual(web.rounds(picked), [["yahoo", "bing", "google"], ["auto"]], picked)

    def test_a_picked_engine_is_asked_alone_first_and_never_twice(self):
        for engine in config.WEB_SEARCH_ENGINES[1:]:
            order = web.rounds(engine)
            self.assertEqual(order[0], [engine])
            flat = [e for r in order for e in r]
            self.assertEqual(len(flat), len(set(flat)), flat)


class SwitchedOffEngines(unittest.TestCase):
    """ddgs answers for an engine it has switched off with its own mix: picking it in the settings changed nothing."""

    def test_they_are_not_offered_and_a_saved_one_is_auto(self):
        with patch.object(web, "WORKING", frozenset({"yahoo", "brave"})):
            self.assertEqual(web.offered(), ["auto", "yahoo", "brave"])
            self.assertEqual(web.rounds("google"), web.rounds("auto"))
            self.assertEqual(web.rounds("brave")[0], ["brave"])
            self.assertEqual(appsettings.search_engines(), ["auto", "yahoo", "brave"])

    def test_the_installed_library_names_its_engines(self):
        from ddgs.engines import ENGINES
        self.assertIn("yahoo", ENGINES["text"])


class ResultTests(unittest.TestCase):
    def test_only_results_with_a_real_address_count(self):
        results = [{"href": "https://a.org/"}, {"href": "http://b.org/x"}, {"href": "/go/v1/abc"}, {"href": ""},
                   {"title": "no address at all"}, {"href": None}]
        self.assertEqual(web.with_address(results), [{"href": "https://a.org/"}, {"href": "http://b.org/x"}])
        self.assertEqual(web.with_address(None), [])
        self.assertEqual(web.with_address([]), [])

    def test_each_result_is_title_address_and_text(self):
        two = GOOD + [{"title": "Docs", "href": "https://www.electronjs.org/docs", "body": "Read me"}]
        text, asked, _ = search({"yahoo": two})
        self.assertEqual(sorted(asked), ["bing", "google", "yahoo"])
        self.assertEqual(text, "Electron\nhttps://www.electronjs.org/\nBuild cross-platform apps\n\n"
                               "Docs\nhttps://www.electronjs.org/docs\nRead me")

    def test_a_page_two_engines_name_comes_first_and_once(self):
        text, _, _ = search({"yahoo": [{"title": "A", "href": "https://a.org/x", "body": "a"}, {"title": "B", "href": "https://www.b.org/p/?utm_source=y", "body": "b"}],
                             "bing": [{"title": "B", "href": "http://b.org/p", "body": "a longer text of b"}]})
        self.assertTrue(text.startswith("B\n"), text)
        self.assertEqual(text.count("b.org/p"), 1)
        self.assertIn("a longer text of b", text)

    def test_the_passage_that_answers_is_in_the_result(self):
        page = "<html><body><main>" + "<p>Nothing of use here.</p>" * 60 + "<p>Electron for Windows on arm64 needs version 6.0.8 or later.</p>" + "<p>More text.</p>" * 60 + "</main></body></html>"
        text, _, _ = search({"yahoo": GOOD}, pages={"https://www.electronjs.org/": page})
        self.assertIn("From the page:", text)
        self.assertIn("6.0.8 or later", text)
        self.assertLess(len(text), 1500)

    def test_a_check_for_robots_is_no_passage(self):
        text, _, _ = search({"yahoo": GOOD}, pages={"https://www.electronjs.org/": "<p>Electron windows arm64</p><p>Automated bot check in progress</p>"})
        self.assertNotIn("From the page", text)

    def test_pages_of_this_pc_are_not_opened(self):
        opened = []
        local = [{"title": "x", "href": h, "body": ""} for h in ("http://127.0.0.1:8080/", "http://192.168.0.1/", "http://localhost/a", "http://nas.local/")]
        with patch.object(web, "_page", lambda u, *a: opened.append(u) or ("", "")):
            asyncio.run(web._read_top(local, "x"))
        self.assertEqual(opened, [])

    def test_a_long_answer_is_clipped(self):
        many = [{"title": f"t{i}", "href": f"https://e.org/{i}", "body": "x" * 5000} for i in range(6)]
        text, _, _ = search({"yahoo": many})
        self.assertLess(len(text), 6 * 5000)


class FallbackTests(unittest.TestCase):
    def test_any_engine_that_finds_something_answers(self):
        for engine in ("yahoo", "bing", "google", "auto"):
            text, _, _ = search({engine: GOOD})
            self.assertIn("https://www.electronjs.org/", text, engine)

    def test_a_refusing_or_empty_engine_does_not_end_the_search(self):
        for other in (RuntimeError("202 Ratelimit"), TimeoutError("timed out"), ValueError("bad page"), [], None,
                      [{"title": "r", "href": "/go/v1/abc", "body": "redirect"}]):
            text, _, _ = search({"yahoo": other, "bing": other, "google": other, "auto": GOOD})
            self.assertIn("Electron", text)
            self.assertNotIn("/go/v1/", text)

    def test_a_slow_engine_does_not_hold_the_answer(self):
        import time
        slow = FakeEngines({"yahoo": GOOD})
        answer = slow.text
        slow.text = lambda q, max_results=None, backend=None: time.sleep(5) if backend == "google" else answer(q, max_results, backend)
        with patch.object(web, "DDGS", slow), patch.object(web, "SETTINGS", {}), patch.object(web, "SECOND_WAIT", 0.2), \
                patch.object(web, "_page", lambda *a: ("Error", "")):
            started = time.monotonic()
            self.assertIn("Electron", asyncio.run(web.search("electron")))
        self.assertLess(time.monotonic() - started, 2.5)

    def test_the_picked_engine_answers_alone_when_it_can(self):
        text, asked, _ = search({"google": GOOD, "yahoo": [{"title": "other", "href": "https://o.org", "body": ""}]}, picked="google")
        self.assertEqual(asked, ["google"])
        self.assertIn("electronjs.org", text)

    def test_when_the_picked_engine_fails_the_usual_ones_take_over(self):
        text, asked, _ = search({"duckduckgo": RuntimeError("202 Ratelimit"), "yahoo": GOOD}, picked="duckduckgo")
        self.assertEqual(asked[0], "duckduckgo")
        self.assertIn("Electron", text)


class WhenNothingAnswersTests(unittest.TestCase):
    def test_nothing_found_anywhere(self):
        text, asked, _ = search({})
        self.assertEqual(sorted(asked), ["auto", "bing", "google", "yahoo"])
        self.assertTrue(text.startswith("Nothing found for: electron windows arm64."), text)
        self.assertIn("fetch_url", text)                    # the model is told what to do next

    def test_a_real_error_at_the_end_is_one_clear_line(self):
        text, _, _ = search({"auto": TimeoutError("timed out")})
        self.assertTrue(text.startswith("Error: web search failed (TimeoutError: timed out)."), text)
        self.assertIn("fetch_url", text)
        self.assertNotIn("Traceback", text)

    def test_a_long_error_is_cut(self):
        text, _, _ = search({"auto": RuntimeError("x" * 5000)})
        self.assertLess(len(text), 600)

    def test_without_the_ddgs_library(self):
        with patch.object(web, "DDGS", None):
            text = asyncio.run(web.search("anything"))
        self.assertTrue(text.startswith("Error: web search is unavailable"))
        self.assertIn("pip install ddgs", text)


class FetchTests(unittest.TestCase):
    PAGE = ("<html><head><title>Guide</title></head><body><nav>menu</nav><main>" + "".join(f"<h2>Part {i}</h2><p>General words about topic {i}, nothing more.</p>" for i in range(90)) +
            "<h2>Limits</h2><p>The default timeout of a request is 45 seconds.</p><p>See the <a href='/docs/timeouts#top'>timeout reference</a>.</p></main></body></html>")

    def fetch(self, url, find=None, **pages):
        with patch.object(web, "PAGES", {}), patch.object(web, "_get", lambda u, timeout=None, key=None: pages.get(u, "Error: fetch failed: HTTPError: HTTP Error 404: Not Found")):
            return asyncio.run(web.fetch(url, find))

    def test_find_gives_the_passage_and_the_way_on(self):
        text = self.fetch("https://a.org/guide", "default timeout", **{"https://a.org/guide": self.PAGE})
        self.assertIn("45 seconds", text)
        self.assertIn("https://a.org/docs/timeouts", text)
        self.assertLess(len(text), 4600)

    def test_find_without_a_match_says_so(self):
        text = self.fetch("https://a.org/guide", "zebra", **{"https://a.org/guide": self.PAGE})
        self.assertIn('no word of "zebra"', text)

    def test_without_find_the_page_is_whole(self):
        text = self.fetch("https://a.org/guide", **{"https://a.org/guide": self.PAGE})
        self.assertIn("topic 3,", text)
        self.assertIn("45 seconds", text)

    def test_russian_words_in_another_form_are_found(self):
        from maxedcode.tools import webfind
        text = "Общие слова.\n" * 80 + "Средняя температура января составляет минус два градуса.\n" + "Ещё слова.\n" * 80
        self.assertIn("минус два", webfind.passages(text, "температуры в январе"))

    def test_a_refused_page_comes_from_the_archive(self):
        text = self.fetch("https://a.org/x", **{"https://web.archive.org/web/2id_/https://a.org/x": "<p>Old but useful text.</p>",
                                                "https://a.org/x": "Error: fetch failed: HTTPError: HTTP Error 403: Forbidden"})
        self.assertIn("Old but useful text", text)
        self.assertIn("may be old", text)

    def test_a_page_of_the_home_network_is_never_looked_up_in_the_archive(self):
        asked = []
        with patch.object(web, "PAGES", {}), patch.object(web, "_get", lambda u, timeout=None, key=None: asked.append(u) or "Error: fetch failed: HTTPError: HTTP Error 403: Forbidden"):
            asyncio.run(web.fetch("http://192.168.0.5/secret"))
        self.assertEqual(asked, ["http://192.168.0.5/secret"])

    def test_a_github_page_is_read_through_its_api(self):
        api = "https://api.github.com/repos/o/r"
        text = self.fetch("https://github.com/o/r", **{
            api: json.dumps({"full_name": "o/r", "description": "A tool", "stargazers_count": 7, "language": "Go", "license": None, "pushed_at": "2026-12-01T", "default_branch": "main"}),
            api + "/contents": json.dumps([{"name": "README.md", "type": "file", "size": 5}, {"name": "src", "type": "dir"}]),
            "https://raw.githubusercontent.com/o/r/main/README.md": "# r\nInstall it with go install."})
        for part in ("A tool", "src/", "go install", "stars: 7"):
            self.assertIn(part, text)

    def test_a_strange_answer_of_an_api_falls_back_to_the_page(self):
        text = self.fetch("https://github.com/o/r", **{"https://api.github.com/repos/o/r": "[1, 2]", "https://github.com/o/r": "<main><p>" + "The page itself. " * 100 + "</p></main>"})
        self.assertIn("The page itself.", text)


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
