"""Voice: what a phrase means, what is said aloud, the conversation's steps. No microphone, no models, no packages."""
import json
import sys
import tempfile
import threading
import time
import types
from types import SimpleNamespace as N
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from maxedcode import voice
from maxedcode.models import slots
from maxedcode.settings import texts
from maxedcode.voice import brain, client, engine, install, languages, owner, service, talker, text as tx
from maxedcode.voice.service import Events, Service
from maxedcode.voice.talk import SPOKEN_LIMIT, Talk

NAMES = "джарвис, jarvis"


def decide(text, **kw):
    return tx.decide(text, **{"names": NAMES, "awake": False, "busy": False, **kw})


class Phrases(unittest.TestCase):
    def test_called_by_name(self):
        for said, rest in (("Джарвис, открой браузер.", "открой браузер."), ("Эй, Джарвис!", ""), ("Jarvis open Chrome", "open Chrome"),
                           ("Жарвис, который час?", "который час?"), ("Открой почту, Джарвис.", "Открой почту")):
            self.assertEqual(tx.wake(said, NAMES), (True, rest), said)

    def test_not_called(self):
        for said in ("Я вчера смотрел фильм про Джарвис.", "Сервис не работает", "Открой браузер", "", "Чарльз пришёл"):
            self.assertFalse(tx.wake(said, NAMES)[0], said)

    def test_a_name_of_several_words(self):
        self.assertEqual(tx.wake("Окей компьютер, привет", "окей компьютер"), (True, "привет"))

    def test_stop_is_the_whole_phrase(self):
        for said in ("Стоп.", "Хватит!", "stop", "Ну стоп, стоп", "Стоп, пожалуйста"):
            self.assertTrue(tx.is_stop(said), said)
        for said in ("Стоп-кадр сохрани в файл", "останови контейнер docker", "stop the container", "не надо"):
            self.assertFalse(tx.is_stop(said), said)

    def test_only_a_plain_yes_approves(self):
        for said in ("Да", "Да, давай.", "разрешаю", "yes", "Да, конечно"):
            self.assertIs(tx.yes_no(said), True, said)
        for said in ("Нет", "Не надо", "да нет", "стоп", "Не разрешаю", "no"):
            self.assertIs(tx.yes_no(said), False, said)
        for said in ("Okay.", "Yeah.", "ага", "Да что это вообще такое", "а что ты хочешь сделать", "может быть", "", "да удали другой файл"):
            self.assertIsNone(tx.yes_no(said), said)

    def test_own_voice_is_echo(self):
        spoken = "Готово. Я запустил тесты: двенадцать прошли, один упал."
        self.assertTrue(tx.is_echo("я запустил тесты двенадцать прошли", spoken))
        self.assertTrue(tx.is_echo("тесты", spoken))
        self.assertFalse(tx.is_echo("покажи какой упал", spoken))
        self.assertFalse(tx.is_echo("стоп", spoken))
        self.assertFalse(tx.is_echo("стоп", ""))

    def test_decide(self):
        self.assertEqual(decide("Какая погода?"), ("ignore", ""))
        self.assertEqual(decide("Джарвис"), ("wake", ""))
        self.assertEqual(decide("Джарвис, какая погода?"), ("command", "какая погода?"))
        self.assertEqual(decide("Какая погода?", awake=True), ("command", "Какая погода?"))
        self.assertEqual(decide("Купи молока", busy=True)[0], "ignore")           # talk in the room while it works
        self.assertEqual(decide("Джарвис, и ещё почту", busy=True), ("command", "и ещё почту"))
        self.assertEqual(decide("Стоп", busy=True)[0], "stop")
        self.assertEqual(decide("Стоп")[0], "ignore")                             # nobody spoke to it
        self.assertEqual(decide("Спасибо", awake=True)[0], "sleep")

    def test_interrupting(self):
        said = "Сегодня в Варшаве облачно, плюс два градуса."
        self.assertEqual(decide("сегодня в Варшаве облачно", speaking=said)[0], "ignore")
        self.assertEqual(decide("А что будет завтра?", speaking=said)[0], "command")
        self.assertEqual(decide("ага", speaking=said)[0], "ignore")
        self.assertEqual(decide("Замо", speaking=said)[0], "hush")                # cut short: quiet at least
        self.assertEqual(decide("стоп", speaking=said)[0], "stop")
        self.assertEqual(decide("А что будет завтра?", speaking=said, barge="word")[0], "ignore")
        self.assertEqual(decide("Джарвис, а завтра?", speaking=said, barge="word")[0], "command")

    def test_approval(self):
        ask = {"approval": True, "busy": True}
        self.assertEqual(decide("Да", **ask)[0], "yes")
        self.assertEqual(decide("Нет", **ask)[0], "no")
        self.assertEqual(decide("Стоп", **ask)[0], "no")
        self.assertEqual(decide("Да", speaking="Разрешаешь выполнить команду?", **ask)[0], "ignore")   # only in silence
        self.assertNotEqual(decide("Да что ты делаешь-то?", awake=True, **ask)[0], "yes")
        # the question itself, heard from the speakers, is never the answer
        self.assertEqual(decide("да или нет", speaking="Скажи: да или нет.", **ask)[0], "ignore")


class EveryLanguage(unittest.TestCase):
    def test_words_and_phrases_are_complete_and_safe(self):
        en = languages.pack("en")
        for lang, about in languages.LANGS.items():
            p, lex = languages.pack(lang), tx.lexicon(lang)
            self.assertIn(about[1], install.ASR, lang)
            self.assertIn(lang, languages._shipped(), lang)
            self.assertEqual({k: type(v) for k, v in p["say"].items()}, {k: type(v) for k, v in en["say"].items()}, lang)
            for key, want in (("yes", True), ("no", False), ("stop", False)):
                for w in p[key]:
                    self.assertIs(tx.yes_no(w, lex), want, (lang, key, w))
            for w in p["stop"]:
                self.assertTrue(tx.is_stop(w, lex), (lang, w))
            for w in p["nod"]:                                    # said along or misheard: never a permission
                self.assertIsNot(tx.yes_no(w, lex), True, (lang, w))
            names = ",".join(lex.names)
            for n in p["names"]:
                self.assertEqual(tx.decide(n, names=names, awake=False, busy=False, lex=lex)[0], "wake", (lang, n))

    def test_the_name_with_a_request(self):
        for lang, said, rest in (("de", "Hey Jarvis, öffne den Browser.", "öffne den Browser."), ("ja", "ジャービス、ブラウザを開いて。", "ブラウザを開いて。"),
                                 ("ar", "جارفيس، افتح المتصفح.", "افتح المتصفح."), ("hi", "जार्विस, ब्राउज़र खोलो।", "ब्राउज़र खोलो।"),
                                 ("zh", "贾维斯，打开浏览器。", "打开浏览器。"), ("pl", "Jarwis, otwórz pocztę.", "otwórz pocztę."),
                                 ("ko", "자비스, 브라우저를 열어줘.", "브라우저를 열어줘.")):
            lex = tx.lexicon(lang)
            self.assertEqual(tx.wake(said, ",".join(lex.names), lex), (True, rest), lang)

    def test_a_longer_phrase_is_not_a_command(self):
        for lang, said in (("de", "Stopp den Docker-Container"), ("fr", "arrête le serveur"), ("ja", "サーバーを止めてください"), ("es", "para mañana compra pan")):
            self.assertFalse(tx.is_stop(said, tx.lexicon(lang)), said)

    def test_cyrillic_for_a_latin_word(self):
        self.assertIs(tx.yes_no("Так.", tx.lexicon("pl")), True)       # as Parakeet wrote a Polish "tak"
        self.assertTrue(tx.is_stop("Стоп.", tx.lexicon("cs")))

    def test_sentences_without_spaces(self):
        s = tx.Sentences()
        self.assertEqual(s.feed("確認しました。次に進みます。まだ") + s.end(), ["確認しました。", "次に進みます。", "まだ."])
        self.assertTrue(tx.finished("止めて。") and tx.finished("रुको।"))

    def test_a_point_after_a_word_that_leads_on_ends_nothing(self):
        for lang, said, done in (("ru", "Открой файл и.", False), ("ru", "Открой файл.", True), ("ru", "Поставь громкость на.", False), ("ru", "Включи его!", True),
                                 ("en", "Open the file and.", False), ("en", "Turn it on.", True), ("en", "Because of what?", True), ("en", "And.", True),
                                 ("de", "Mach das Licht an.", True), ("de", "Öffne den Ordner und.", False), ("da", "Slå lyset fra.", True),
                                 ("fr", "Ouvre-le.", True), ("fr", "Ouvre le dossier de.", False), ("ja", "ファイルを。", False), ("ja", "開いて。", True),
                                 ("hi", "फ़ाइल को।", False), ("zh", "打开文件。", True), ("zh", "打开文件然后。", False)):
            self.assertEqual(tx.finished(said, tx.lexicon(lang)), done, (lang, said))

    def test_every_language_has_such_words(self):
        for lang in languages.LANGS:
            self.assertGreater(len(languages.pack(lang)["lead"]), 4, lang)
        self.assertTrue(tx.is_echo("次に進みます", "確認しました。次に進みます。"))

    def test_which_language_to_read_in(self):
        self.assertEqual([languages.of_text(t, lang) for t, lang in (("Привет", "ru"), ("Hello", "ru"), ("Hallo", "de"), ("こんにちは", "ja"))],
                         ["ru", "en", "de", "ja"])

    def test_choosing(self):
        with patch.object(voice, "language", lambda: "en"):
            for own, want in (("pl", "pl"), ("xx", "en"), ("", "en")):
                with patch.object(languages, "system", lambda own=own: own):
                    self.assertEqual(languages.chosen({"language": ""}), want)
            self.assertEqual(languages.chosen({"language": "ja"}), "ja")

    def test_own_phrases_are_laid_over(self):
        with tempfile.TemporaryDirectory() as d, patch.object(voice, "HOME", Path(d)):
            (Path(d) / "phrases").mkdir()
            (Path(d) / "phrases" / "de.json").write_text('{"names": ["computer"], "say": {"wait": "Sofort.", "ack": 5}}', encoding="utf-8")
            p = languages.pack("de")
            self.assertEqual((p["names"], p["say"]["wait"], len(p["say"]["ack"])), (["computer"], "Sofort.", 3))
            self.assertIn("ja", p["yes"])


class Packages(unittest.TestCase):
    """Only ready-made builds are installed. WebRTC's echo canceller is optional: Windows on ARM has no build of it,
    and the voice installed with an error there (2026-12-27); a needed package without a build is named plainly."""

    def setUp(self):
        self.lib = Path(tempfile.mkdtemp()) / "lib"
        self.addCleanup(lambda: __import__("shutil").rmtree(self.lib.parent, True))
        # nothing is built or kept on this computer: a test with a compiler here must not start a real build
        for name, value in (("LIB", self.lib), ("WHEELS", self.lib.parent / "wheels"), ("can_build", lambda: False)):
            patcher = patch.object(install, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def run_install(self, fails=()):
        asked = []

        def pip(target, packages, *more):
            asked.append(packages)
            target.mkdir(parents=True, exist_ok=True)
            return "nope" if any(p in fails for p in packages) else ""
        with patch.object(install, "pip_install", pip):
            install.install_packages(lambda what, part: None)
        return asked

    def test_without_the_optional_one_the_voice_is_still_ready(self):
        asked = self.run_install(fails=install.OPTIONAL)
        self.assertEqual(asked, [install.PACKAGES, *[(o,) for o in install.OPTIONAL]])
        self.assertTrue(install.packages_ready())
        self.assertEqual((self.lib / ".ready").read_text(encoding="utf-8").splitlines(), list(install.PACKAGES))

    def test_with_it_too(self):
        self.run_install()
        self.assertTrue(install.packages_ready())
        self.assertIn(install.OPTIONAL[0], (self.lib / ".ready").read_text(encoding="utf-8"))

    def test_a_needed_one_that_fails_stops_and_leaves_nothing(self):
        with self.assertRaises(RuntimeError):
            self.run_install(fails=install.PACKAGES[:1])
        self.assertFalse(self.lib.exists())
        self.assertFalse(install.packages_ready())

    def test_an_install_of_the_old_list_stays_ready(self):
        self.lib.mkdir(parents=True)
        (self.lib / ".ready").write_text("\n".join([*install.PACKAGES[:2], "pywebrtc-audio==0.2.0", install.PACKAGES[2]]),
                                         encoding="utf-8")
        self.assertTrue(install.packages_ready())

    def test_a_missing_build_is_named(self):
        uv = ("Because pywebrtc-audio==0.2.0 has no usable wheels and you require pywebrtc-audio==0.2.0, we can "
              "conclude that your requirements are unsatisfiable.")
        pip = "ERROR: No matching distribution found for sherpa-onnx==2.0.4"
        self.assertIn("pywebrtc-audio has no ready-made build for", install.install_error(uv))
        self.assertIn("sherpa-onnx has no ready-made build for", install.install_error(pip))
        self.assertIn("no internet", install.install_error("Connection reset by peer"))


class OptionalBuilt(unittest.TestCase):
    """WebRTC's canceller has no ready-made build for Windows on ARM: it is built here when a compiler is, once, and
    kept (voice.WHEELS); without a compiler the voice does without it. An install that has the needed packages
    already gets it too (add_optional), and a try that did not work is not repeated."""

    def setUp(self):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__("shutil").rmtree(root, True))
        self.lib = root / "lib"
        self.lib.mkdir()
        (self.lib / ".ready").write_text("\n".join(install.PACKAGES), encoding="utf-8")
        for name, value in (("LIB", self.lib), ("WHEELS", root / "wheels")):
            patcher = patch.object(install, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def top_up(self, compiler=True, builds=True):
        built = []

        def pip(target, packages, *more):
            return "" if built else "no usable wheels"

        def build(package):
            if builds:
                built.append(package)
            return "" if builds else "the compiler failed"
        with patch.object(install, "pip_install", pip), patch.object(install, "can_build", lambda: compiler), \
                patch.object(install, "build_wheel", build):
            install.add_optional()
        return built

    def ready(self):
        return (self.lib / ".ready").read_text(encoding="utf-8").splitlines()

    def test_it_is_built_here_and_installed(self):
        self.assertEqual(self.top_up(), list(install.OPTIONAL))
        self.assertEqual(self.ready(), [*install.PACKAGES, *install.OPTIONAL])

    def test_without_a_compiler_the_voice_does_without_it_and_does_not_try_again(self):
        self.assertEqual(self.top_up(compiler=False), [])
        self.assertEqual(self.ready(), list(install.PACKAGES))
        self.assertEqual((self.lib / ".tried").read_text(encoding="utf-8").splitlines(), list(install.OPTIONAL))
        with patch.object(install, "can_build") as asked:
            install.add_optional()
        asked.assert_not_called()

    def test_a_failed_build_leaves_the_voice_ready(self):
        self.top_up(builds=False)
        self.assertTrue(install.packages_ready())

    def test_one_built_before_is_used_as_a_ready_made_one(self):
        install.WHEELS.mkdir()
        with patch.object(install.subprocess, "run") as run:
            run.return_value = N(returncode=0, stdout=b"", stderr=b"")
            install.pip_install(self.lib, install.OPTIONAL, "--no-deps")
        self.assertIn("--find-links", run.call_args.args[0])


@unittest.skipUnless(__import__("importlib").util.find_spec("numpy"), "numpy is not installed")
class EchoLeft(unittest.TestCase):
    """The own canceller in a simulated room: what is left of its echo where speech is looked for (speech()) is
    taken out too, more than the filter alone does, most of all while it still learns; a person talking over the
    voice is kept, so interrupting it still works."""
    RATE = 16000

    def talk(self, rng, seconds, loud):
        import numpy as np
        n = int(seconds * self.RATE)
        x = np.convolve(rng.standard_normal(n), np.hanning(9), "same")
        env, at = np.zeros(n), 0
        while at < n:
            on = int(rng.uniform(0.12, 0.25) * self.RATE)
            env[at:at + on] = (np.hanning(on) * rng.uniform(0.5, 1.0))[:n - at]
            at += on + int(rng.uniform(0.03, 0.12) * self.RATE)
        return x * env * loud / (np.abs(x * env).max() + 1e-9)

    def test_echo_goes_and_a_person_stays(self):
        import numpy as np
        from maxedcode.voice.echo import BLOCK, Canceller
        rng, r = np.random.default_rng(0), self.RATE
        far = self.talk(rng, 10, 0.5).astype(np.float32)
        room = np.zeros(2400)
        room[640] = 0.5
        room[640:] += rng.standard_normal(1760) * np.exp(-np.arange(1760) / 700) * 0.08
        echo = np.convolve(far, room)[:len(far)]
        echo = echo + 0.05 * np.tanh(4 * echo)
        person = np.zeros_like(far)
        person[int(6.5 * r):int(8.0 * r)] = self.talk(rng, 1.5, 0.35)
        near = (echo + person + rng.standard_normal(len(far)) * 1e-3).astype(np.float32)
        c = Canceller(np)
        clean, speech = [], []
        for i in range(0, len(far) - BLOCK + 1, BLOCK):
            clean.append(c.process(near[i:i + BLOCK], far[i:i + BLOCK]))
            speech.append(c.speech())
        clean, speech = np.concatenate(clean), np.concatenate(speech)

        def db(a, b):
            return 10 * np.log10((a ** 2).mean() / max((b ** 2).mean(), 1e-20))
        first, only, both = slice(int(0.3 * r), int(1.5 * r)), slice(3 * r, int(6.4 * r)), slice(int(6.6 * r), int(7.9 * r))
        self.assertGreater(db(near[first], speech[first]), db(near[first], clean[first]) + 6)   # while it learns
        self.assertGreater(db(near[only], speech[only]), 30)
        self.assertGreater(db(near[only], speech[only]), db(near[only], clean[only]) + 3)
        self.assertGreater(-db(person[both], speech[both]), -2)       # the person talking over it: kept


class Models(unittest.TestCase):
    """The recognizer and the voice that speaks come from the settings, so another model can take their place; by
    default the recognizer is the spoken language's and the voice is Supertonic 3."""

    def test_by_default_the_language_picks_the_recognizer(self):
        self.assertEqual(install.recognizer({"recognizer": ""}, "ru"), "giga")
        self.assertEqual(install.recognizer({"recognizer": ""}, "en"), "parakeet")
        self.assertEqual(install.speech({}), "supertonic3")

    def test_a_picked_recognizer_wins_and_is_downloaded(self):
        self.assertEqual(install.recognizer({"recognizer": "qwen"}, "ru"), "qwen")
        with patch.object(voice, "settings", lambda: {**voice.DEFAULTS, "recognizer": "qwen", "language": "ru"}):
            self.assertEqual([name for name, *_ in install.files()], ["vad", "tts", "qwen"])

    def test_an_unknown_model_is_refused(self):
        with self.assertRaises(ValueError):
            voice.clean({"recognizer": "whisper"})
        with self.assertRaises(ValueError):
            voice.clean({"speech": "piper"})
        self.assertEqual(voice.clean({"recognizer": "", "speech": "supertonic3"}), {"recognizer": "", "speech": "supertonic3"})

    def test_another_recognizer_is_loaded_while_the_voice_runs(self):
        s = Service.__new__(Service)
        s.cfg, s.talk, asked = dict(voice.DEFAULTS), None, []
        with patch.object(service, "save", lambda values: values), patch.object(Service, "relearn", lambda self: asked.append(1)):
            s.do({"do": "settings", "values": {"recognizer": "qwen"}})
            s.do({"do": "settings", "values": {"speed": 1.2}})
        self.assertEqual((s.cfg["recognizer"], len(asked)), ("qwen", 1))

    def test_the_window_gets_the_catalog(self):
        catalog = install.catalog()
        self.assertEqual({m["id"] for m in catalog["recognizers"]}, set(install.ASR))
        self.assertEqual([m["id"] for m in catalog["speech"]], ["supertonic3"])
        self.assertTrue(all(isinstance(m["mb"], int) and "ready" in m for m in catalog["recognizers"] + catalog["speech"]))


class Speech(unittest.TestCase):
    def test_markdown_is_not_read_out(self):
        md = ("## Готово\n\n**Файл** `config.json` лежит в `C:\\Users\\me\\proj\\config.json`.\n\n```py\nprint(1)\n```\n"
              "| a | b |\n|---|---|\n| 1 | 2 |\n- первый\n- [второй](https://example.com/x)\n\nСм. https://www.python.org/docs/a ✅")
        said = tx.to_speech(md)
        for bad in ("print", "|", "*", "`", "#", "https", "Users", "example", "✅"):
            self.assertNotIn(bad, said)
        for good in ("Готово.", "config json", "первый.", "второй.", "python org"):
            self.assertIn(good, said)

    def pieces(self, text, step=3):
        s, out = tx.Sentences(), []
        for i in range(0, len(text), step):
            out += s.feed(text[i:i + step])
        return out + s.end()

    def test_sentences_from_a_stream(self):
        got = self.pieces("Первое предложение. Второе, оно длиннее! И третье?")
        self.assertEqual(got, ["Первое предложение.", "Второе, оно длиннее!", "И третье?"])

    def test_the_first_piece_comes_early(self):
        s = tx.Sentences()
        got = s.feed("Я посмотрел все файлы в этой папке, и там нашлось кое-что ещё, о чём стоит")
        self.assertEqual(got, ["Я посмотрел все файлы в этой папке"])

    def test_a_point_inside_does_not_cut(self):
        self.assertEqual(self.pieces("Версия 3.14 вышла. Файл a.txt готов."), ["Версия 3.14 вышла.", "Файл a txt готов."])

    def test_code_and_calls_written_as_text_are_silent(self):
        got = self.pieces("Вот код:\n```python\nx = 1. \ny = 2. \n```\nГотово. <tool_call>{\"name\": \"x\"}</tool_call> Дальше.")
        self.assertEqual(got, ["Вот код:", "Готово.", "Дальше."])
        self.assertEqual(self.pieces("Смотрю. <tool_call>{\"name\": \"powershell\""), ["Смотрю."])

    def test_nothing_is_lost_whatever_the_pieces(self):
        text = "Раз два три, четыре пять шесть семь восемь девять. " * 12
        want = "".join(tx.words(text))
        for step in (1, 5, 17, 400):
            self.assertEqual("".join(tx.words(" ".join(self.pieces(text, step)))), want, step)


class Silence(unittest.TestCase):
    def test_the_edges_are_cut_the_words_stay(self):
        try:
            np = engine.libs()[0]
        except ImportError:
            self.skipTest("numpy comes with the voice")
        rate = 1000
        word, soft = np.full(500, 0.5, dtype=np.float32), np.full(100, 0.02, dtype=np.float32)
        quiet = np.zeros(600, dtype=np.float32)
        for text, pause in (("Готово.", 280), ("Сначала,", 120)):
            for after in (quiet, quiet[:50]):            # a pause is there even when the voice left none
                got = engine.trim(np, np.concatenate([quiet, soft, word, soft, after]), rate, text)
                self.assertEqual(len(got), 40 + 700 + pause)
                self.assertTrue((got[40:740] > 0).all())
        self.assertEqual(len(engine.trim(np, quiet, rate, "x")), 600)


class Paused(unittest.TestCase):
    def test_it_goes_on_from_the_same_place(self):
        try:
            import numpy as np
        except ImportError:
            try:
                np = engine.libs()[0]
            except ImportError:
                self.skipTest("numpy comes with the voice")
        from maxedcode.voice.audio import Speaker
        with patch("maxedcode.voice.audio.libs", lambda: (np, None)), patch.object(Speaker, "_open", lambda self: None):
            s = Speaker({"volume": 1.0})
            s.play(np.ones(44100, dtype=np.float32), 44100, "x")
            out = np.zeros((441, 1), dtype=np.float32)
            s.duck(True, True)
            for _ in range(20):
                s._fill(out, 441, None, None)
            at = s.clips[0][3]
            s._fill(out, 441, None, None)
            self.assertEqual((s.clips[0][3], float(abs(out).max())), (at, 0.0))
            self.assertTrue(s.saying())                  # what it was saying is still known: echo is told from a request
            s.duck(False)
            for _ in range(10):
                s._fill(out, 441, None, None)
            self.assertEqual(s.clips[0][3], at + 4410)
            self.assertGreater(float(out.max()), 0.9)


class FakeSpeaker:
    np = None

    def __init__(self):
        self.said, self.active, self.now = [], False, ""

    def play(self, samples, rate, text=""):
        if text:
            self.said.append(text)

    def saying(self, within=1.5):
        return self.now

    def duck(self, on, hold=False):
        self.ducked, self.held = on, hold

    def stop(self):
        self.active, self.now = False, ""

    def tick(self):
        pass

    close = tick


class FakeBrain:
    name = ""

    def __init__(self):
        self.busy, self.did, self.seen = False, [], time.monotonic()

    def start(self, text, asides=()):
        self.busy, self.asides = True, list(asides)
        self.did.append(("start", text))

    def steer(self, text, asides=()):
        self.asides = list(asides)
        self.did.append(("steer", text))

    def stop(self):
        self.did.append(("stop",))

    asks = True

    def question(self, text):
        self.did.append(("question", text))
        return self.asks

    def approve(self, rid, ok):
        self.did.append(("approve", rid, ok))

    def warm(self):
        self.did.append(("warm",))

    def tick(self):
        pass

    close = new_chat = tick


class Conversation(unittest.TestCase):
    def setUp(self):
        cfg = {**voice.DEFAULTS, "sounds": False, "pause": 0.4, "language": "ru"}
        mic = types.SimpleNamespace(error="", level=0.0, open=lambda: None, close=lambda: None)
        self.ear = types.SimpleNamespace(talking=False, feed=lambda f: [], reset=lambda: None)
        self.speaker, self.events = FakeSpeaker(), []
        self.talk = Talk(cfg, mic, self.ear, None, self.speaker, lambda kind, **d: self.events.append((kind, d)))
        self.talk.local = self.talk.brain = self.brain = FakeBrain()
        self.talk.talker = types.SimpleNamespace(room=lambda ours=1: False, refresh=lambda: None, ask=None)

    def meanwhile(self, text, reply=None):
        """Said while a turn runs; reply: what the second voice writes in a free slot (None: no slot is free)."""
        self.asked = []
        if reply is not None:
            def ask(heard, status, before=()):
                self.asked.append((heard, status, list(before)))
                yield from (reply[i:i + 3] for i in range(0, len(reply), 3))
            self.talk.talker.room, self.talk.talker.ask = (lambda ours=1: True), ask
        n = len([e for e in self.events if e[0] == "side"])
        self.talk.submit(text)
        until = time.monotonic() + 5
        while len([e for e in self.events if e[0] == "side"]) == n and time.monotonic() < until:
            time.sleep(0.005)

    def wait_side(self):
        until = time.monotonic() + 5
        while not any(e[0] == "side" for e in self.events) and time.monotonic() < until:
            time.sleep(0.005)

    def queued(self):
        return [t for g, t in self.talk.queue if g == self.talk.gen]

    def test_the_first_step_is_heard_only_from_who_talks_to_it(self):
        heard = []
        self.talk.early.hear = lambda said, mode, whole=False: heard.append((said, mode, whole))
        self.talk.on_words("открой телеграм")                        # asleep, not called by name
        self.assertEqual(heard, [])
        self.talk.on_words("Джарвис, открой телеграм")
        self.assertEqual(heard, [("открой телеграм", "auto", False)])
        self.talk.awake_until = time.monotonic() + 9
        self.talk.said = "Слушай."
        self.talk.on_words("открой почту")
        self.assertEqual(heard[-1][0], "Слушай. открой почту")
        self.brain.busy = True                                       # a turn runs: the words are for it
        self.talk.on_words("открой почту")
        self.assertEqual(len(heard), 2)

    def test_the_turn_waits_for_a_step_on_its_way_and_hears_of_it(self):
        told = {}
        self.brain.start = lambda text, asides=(), did="": told.update(text=text, did=did)
        self.talk.early.did, self.talk.early.since = "opened Telegram", time.monotonic()
        self.talk.said, self.talk.deadline = "открой телеграм", time.monotonic() - 1
        self.talk.step(None)
        self.assertEqual(told, {})
        self.talk.early.since = 0.0
        self.talk.step(None)
        self.assertEqual(told, {"text": "открой телеграм", "did": "opened Telegram"})

    def did(self):
        return [x for x in self.brain.did if x[0] != "warm"]

    def test_a_question_goes_to_the_agent_after_the_pause(self):
        self.talk.on_text("Джарвис, какая погода?")
        self.talk.step(None)
        self.assertEqual(self.did(), [("start", "какая погода?")])
        self.assertIn(("warm",), self.brain.did)          # its process was started before the phrase was over

    def test_an_unfinished_phrase_waits_and_is_joined(self):
        self.talk.on_text("Джарвис, найди мне")
        self.talk.step(None)
        self.assertEqual(self.did(), [])
        self.talk.on_text("билеты в Краков.")
        self.talk.step(None)
        self.assertEqual(self.did(), [("start", "найди мне билеты в Краков.")])

    def test_it_waits_while_the_user_still_talks(self):
        self.talk.on_text("Джарвис, открой файл.")
        self.ear.talking = True
        self.talk.step(None)
        self.assertEqual(self.did(), [])

    def test_silent_until_called(self):
        self.talk.on_text("Какая погода?")
        self.talk.step(None)
        self.assertEqual(self.brain.did, [])

    def test_the_answer_is_said_while_it_is_written(self):
        self.talk.submit("привет")
        for p in ("Приве", "т! Как ", "дела? Я тут"):
            self.talk.on_delta(p)
        self.assertEqual(self.queued(), ["Привет!", "Как дела?"])
        self.talk.on_message("Привет! Как дела? Я тут", [])
        self.talk.on_result("Привет! Как дела? Я тут")
        self.assertEqual(self.queued(), ["Привет!", "Как дела?", "Я тут."])

    def test_an_answer_without_a_stream_is_said_once(self):
        self.talk.submit("привет")
        self.talk.on_message("Готово.", [])
        self.talk.on_result("Готово.")
        self.assertEqual(self.queued(), ["Готово."])

    def test_a_question_of_the_agent_is_said(self):
        self.talk.submit("удали файл")
        self.talk.on_message("", [{"name": "ask_user"}])
        self.talk.on_result("Какой файл удалить?")
        self.assertEqual(self.queued(), ["Какой файл удалить?"])

    def test_stop_ends_the_turn_and_the_voice(self):
        self.talk.submit("расскажи")
        self.talk.on_delta("Жил был кот. И пёс. ")
        self.talk.on_text("Стоп.")
        self.assertEqual(self.queued(), [])
        self.assertIn(("stop",), self.brain.did)
        self.talk.on_delta("И ещё мышь. ")                # what still comes is not said
        self.assertEqual(self.queued(), [])

    def test_talked_over_it_falls_silent(self):
        t, s = self.talk, self.speaker
        s.active = self.ear.talking = True
        t.make_way(100.0)
        self.assertEqual((s.ducked, s.held), (True, False))
        t.make_way(101.0)
        self.assertEqual(s.held, not t.owner)            # with "answer only me" anybody else only makes it quieter
        self.ear.talking = False                         # nothing came of it: it reads on
        t.make_way(101.1)
        self.assertEqual((s.ducked, s.held), (False, False))
        for barge, mistaken in (("word", 0.0), ("any", 300.0)):          # only its name counts; it was its own echo
            t.cfg["barge"], t.mistaken, self.ear.talking = barge, mistaken, True
            t.make_way(200.0)
            t.make_way(202.0)
            self.assertEqual((s.ducked, s.held), (True, False))
            self.ear.talking = False
            t.make_way(203.0)

    def test_the_old_answer_does_not_go_on_before_the_new_words_are_sent(self):
        self.talk.submit("погода")
        self.talk.on_delta("Сегодня облачно. ")
        self.speaker.now = "Сегодня облачно."
        self.talk.on_text("А в Кракове какая")
        self.talk.on_delta("Завтра будет дождь. ")       # still written while the pause is waited for
        self.assertEqual(self.queued(), [])

    def test_a_click_on_the_orb_is_only_the_microphone(self):
        from maxedcode.voice.service import Service
        s = Service.__new__(Service)
        s.talk = self.talk
        self.talk.submit("расскажи")
        self.talk.on_delta("Первое предложение ответа. Второе предложение ответа. ")
        said, stopped = self.queued(), []
        self.brain.stop = lambda: stopped.append(1)
        self.assertTrue(said and self.talk.brain.busy)
        s.tap()
        self.assertTrue(self.talk.muted)
        s.tap()
        self.assertFalse(self.talk.muted)
        self.assertTrue(self.talk.awake)                 # it hears again, and the answer goes on
        self.assertEqual((self.queued(), stopped), (said, []))
        s.press()                                        # the key still silences it
        self.assertEqual((self.queued(), stopped), ([], [1]))

    def test_a_click_calls_it_when_it_sleeps(self):
        from maxedcode.voice.service import Service
        s = Service.__new__(Service)
        s.talk = self.talk
        s.tap()
        self.assertTrue(self.talk.awake and not self.talk.muted)
        s.tap()
        self.assertTrue(self.talk.muted)
        s.tap()
        self.assertTrue(self.talk.awake and not self.talk.muted)

    def test_the_microphone_off_leaves_the_answer(self):
        self.talk.submit("расскажи")
        self.talk.on_delta("Первое предложение ответа. Второе предложение ответа. ")
        self.talk.said, self.talk.deadline = "недоска", time.monotonic()
        self.ear.talking, reset = True, []
        self.ear.reset = lambda: reset.append(1)
        said = self.queued()
        self.talk.mute(True)
        self.talk.step(None)
        self.assertEqual(self.queued(), said)
        self.assertNotIn(("stop",), self.did())
        self.assertEqual(len([x for x in self.did() if x[0] in ("start", "steer")]), 1)      # the half phrase is not sent
        self.assertEqual((self.talk.state, reset), ("off", [1]))
        self.talk.on_delta("Третье предложение ответа. ")
        self.assertEqual(len(self.queued()), len(said) + 1)

    def test_a_new_request_during_the_answer_goes_into_the_turn(self):
        self.talk.submit("погода")
        self.talk.on_delta("Сегодня облачно. Завтра ")
        self.speaker.now = "Сегодня облачно."
        self.brain.asks = False
        self.talk.on_text("А в Кракове какая?")
        self.talk.step(None)
        self.wait_side()
        self.talk.hush()                                  # "got it, ..." is not what is looked at here
        self.assertIn(("steer", "А в Кракове какая?"), self.brain.did)
        self.talk.on_delta("дождь. ")
        self.assertEqual(self.queued(), [])               # the old answer is over
        self.talk.on_message("Сегодня облачно. Завтра дождь.", [])
        self.talk.on_delta("В Кракове солнце. ")
        self.assertEqual(self.queued(), ["В Кракове солнце."])

    def test_approval_by_voice(self):
        self.talk.submit("удали")
        self.talk.on_approval("a1", "powershell", {"command": "Remove-Item x"})
        self.assertEqual(self.events[-1][0], "approval")
        self.talk.on_text("Джарвис, а что там?")           # not an answer: asked again, nothing approved
        self.assertEqual([x for x in self.did() if x[0] == "approve"], [])
        self.talk.on_text("Да.")
        self.assertIn(("approve", "a1", True), self.brain.did)

    def test_a_long_answer_is_cut(self):
        self.talk.submit("расскажи всё")
        self.talk.on_message("Это довольно длинное предложение для чтения вслух. " * 60, [])
        self.assertLess(sum(map(len, self.queued())), SPOKEN_LIMIT + 200)
        self.assertIn(self.queued()[-1], ("Остальное на экране.", "The rest is on the screen."))

    def test_dictation_goes_to_the_field(self):
        self.talk.dictate(True)
        self.talk.on_text("Джарвис, стоп")
        self.assertEqual(self.events[-1], ("dictation", {"text": "Джарвис, стоп"}))
        self.assertEqual(self.did(), [])

    def test_it_falls_asleep(self):
        self.talk.on_text("Джарвис")
        self.assertTrue(self.talk.awake)
        self.talk.on_text("Спасибо.")
        self.assertFalse(self.talk.awake)

    def test_talk_in_a_free_slot_does_not_disturb_the_job(self):
        self.talk.submit("сделай сайт")
        self.talk.on_think("сначала нужна структура страниц")
        self.meanwhile("Ну как там?", "TALK Продумываю структуру страниц. Скоро начну писать.")
        self.assertEqual(self.queued(), ["Продумываю структуру страниц.", "Скоро начну писать."])
        self.assertEqual([x for x in self.did() if x[0] == "steer"], [])
        self.assertIn("структура страниц", self.asked[0][1])          # it knows what the job is about
        self.meanwhile("А сколько будет дважды два?", "TALK Четыре.")
        self.assertEqual(self.asked[0][2], [("Ну как там?", "Продумываю структуру страниц. Скоро начну писать.")])

    def test_words_for_the_job_are_passed_on(self):
        self.talk.submit("сделай сайт")
        self.meanwhile("Как дела?", "TALK Работаю.")
        self.meanwhile("И сделай его синим", "PASS Хорошо, будет синим.")
        self.assertIn(("steer", "И сделай его синим"), self.did())
        self.assertEqual(self.brain.asides, [("Как дела?", "Работаю.")])    # the job learns what was said meanwhile
        self.assertEqual(self.talk.asides, [])

    def test_nothing_is_lost_without_a_slot_or_a_word(self):
        self.talk.submit("сделай сайт")
        self.talk.on_message("", [{"name": "web_search", "arguments": "{}"}])
        self.brain.asks = False                                        # the terminal: its turn cannot be asked unseen
        self.meanwhile("И добавь меню")
        self.assertIn(("steer", "И добавь меню"), self.did())
        self.assertTrue(self.queued()[-1].endswith(("Ищу в интернете.", "Searching the web.")))
        self.meanwhile("И подвал", "Хорошо, добавлю.")                  # the model forgot TALK / PASS
        self.assertIn(("steer", "И подвал"), self.did())

    def ask_turn(self, text):
        self.talk.submit(text)
        until = time.monotonic() + 5
        while not any(x[0] == "question" for x in self.brain.did) and time.monotonic() < until:
            time.sleep(0.005)
        time.sleep(0.02)
        return next(x[1] for x in self.brain.did if x[0] == "question")

    def test_one_slot_the_turn_answers_after_its_step(self):
        self.talk.submit("сделай сайт")
        self.talk.on_message("", [{"name": "read_file"}])
        q = self.ask_turn("Ну как там?")
        self.assertTrue(self.queued()[0].endswith(("Читаю файлы.", "Reading files.")))      # at once, without the model
        self.talk.on_aside(q, "TALK Прочитал три файла.")
        self.assertEqual(self.queued()[-1], "Прочитал три файла.")
        self.assertEqual([x for x in self.did() if x[0] == "steer"], [])                    # nothing entered the job
        self.talk.on_aside(q, "TALK Ещё раз.")                                              # a late double is nobody's
        self.assertEqual(self.queued()[-1], "Прочитал три файла.")

    def test_one_slot_an_addition_becomes_part_of_the_job(self):
        self.talk.submit("сделай сайт")
        self.talk.on_aside(self.ask_turn("Сделай его синим"), "PASS Хорошо, будет синим.")
        self.assertIn(("steer", "Сделай его синим"), self.did())
        self.assertEqual(self.queued()[-1], "Хорошо, будет синим.")

    def test_one_slot_a_failed_question_is_not_lost_nor_read_out(self):
        self.talk.submit("сделай сайт")
        self.talk.on_aside(self.ask_turn("Сделай его синим"), "Side question failed: HTTP 500")
        self.assertIn(("steer", "Сделай его синим"), self.did())
        self.assertFalse(any("failed" in x for x in self.queued()))

    def test_one_slot_the_turn_ended_first(self):
        self.talk.submit("сделай сайт")
        self.ask_turn("Сделай его синим")
        self.assertEqual(self.talk.unanswered(), ["Сделай его синим"])                      # the brain asks it as the next request
        self.assertEqual(self.talk.unanswered(), [])

    def test_a_full_server_falls_back(self):
        self.talk.submit("сделай сайт")
        self.brain.asks = False

        def ask(*a):
            raise TimeoutError("queued")
            yield
        self.talk.talker.room, self.talk.talker.ask = (lambda ours=1: True), ask
        self.talk.submit("И добавь меню")
        self.wait_side()
        self.assertIn(("steer", "И добавь меню"), self.did())

    def test_silence_is_broken(self):
        self.talk.submit("сделай сайт")
        now = self.talk.sound_at
        self.talk.keep_company(now + 0.5)
        self.assertEqual(self.queued(), [])
        self.talk.keep_company(now + 2)
        self.assertEqual(len(self.queued()), 1)                        # "one second", once
        self.talk.hush()
        self.talk.keep_company(now + 3)
        self.assertEqual(self.queued(), [])
        self.talk.on_message("", [{"name": "read_file"}])
        self.talk.keep_company(now + 20)
        self.assertIn(self.queued(), (["Читаю файлы."], ["Reading files."]))

    def test_a_quick_answer_needs_no_one_second(self):
        self.talk.submit("привет")
        self.talk.on_delta("Привет! Чем ")
        self.talk.hush()
        self.talk.keep_company(self.talk.sound_at + 3)
        self.assertEqual(self.queued(), [])

    def test_stop_over_the_second_voice_keeps_the_job(self):
        self.talk.submit("сделай сайт")
        self.meanwhile("Как дела?", "TALK Всё идёт хорошо, я читаю файлы.")
        self.talk.on_text("Стоп.")
        self.assertEqual((self.queued(), ("stop",) in self.brain.did), ([], False))
        self.talk.on_text("Стоп.")                                     # in silence: the job itself
        self.assertIn(("stop",), self.brain.did)

    def test_a_window_that_went_away_is_let_go(self):
        self.talk.attach(brain.Remote("window", lambda *a, **k: None))
        self.talk.brain.seen -= 60
        self.talk.step(None)
        self.assertIs(self.talk.brain, self.talk.local)


class Slots(unittest.TestCase):
    """slots.look on what the servers answer (LM Studio's as seen live 2026-12-23, the others as documented)."""

    def look(self, kind, answers, model="m", base="http://127.0.0.1:8080/v1"):
        with patch.object(slots.servers, "get", lambda url, key="", timeout=0: answers.get(url.rsplit("8080", 1)[-1])):
            return slots.look(base, "", kind, model)

    def test_each_server(self):
        busy, idle = {"id": 0, "is_processing": True}, {"id": 1, "is_processing": False}
        self.assertEqual(self.look("strata", {"/slots": [busy, idle]}), {"total": 2, "busy": 1, "known": True})
        self.assertEqual(self.look("llamacpp", {"/slots": {"error": "disabled"}, "/props": {"total_slots": 4}}), {"total": 4, "busy": None, "known": True})
        lms = {"models": [{"loaded_instances": [{"id": "m", "config": {"parallel": 2}}]}, {"loaded_instances": []}]}
        self.assertEqual(self.look("lmstudio", {"/api/v1/models": lms}), {"total": 2, "busy": None, "known": True})
        self.assertEqual(self.look("koboldcpp", {"/api/extra/perf": {"idle": 0, "queue": 1}}), {"total": 1, "busy": 1, "known": False})
        self.assertEqual(self.look("vllm", {"/metrics": 'vllm:num_requests_running{model="m"} 3.0'})["busy"], 3)
        self.assertGreater(self.look("", {}, base="https://api.openai.com/v1")["total"], 2)

    def test_unsure_is_one_slot(self):
        for kind in ("", "strata", "lmstudio", "koboldcpp", "ollama"):
            with patch.object(slots.servers, "env_value", lambda n: ""):
                seen = self.look(kind, {})
                self.assertEqual((seen["total"], seen["known"]), (1, False), kind)

    def test_the_users_number_wins(self):
        seen = {"total": 1, "busy": 1, "known": False}
        self.assertEqual(slots.free(slots.told(seen, 3), 1), 2)
        self.assertEqual(slots.told(seen, 0), seen)

    def test_the_turns_own_slot_is_never_free(self):
        for total, busy, ours, want in ((1, 0, 1, 0), (2, 0, 1, 1), (2, 1, 1, 1), (2, 2, 1, 0), (4, 2, 1, 2), (2, None, 1, 1), (2, None, 2, 0)):
            self.assertEqual(slots.free({"total": total, "busy": busy}, ours), want, (total, busy, ours))

    def test_talk_or_pass(self):
        for text, want in (("TALK Да.", ("TALK", "Да.")), ("**PASS** - Понял.", ("PASS", "Понял.")), ("TA", ("", "")), ("TALK", ("", "")),
                           ("talk: ок", ("TALK", "ок")), ("Хорошо", ("PASS", "Хорошо"))):
            self.assertEqual(talker.split(text), want, text)


class Files(unittest.TestCase):
    def test_settings_are_checked(self):
        with tempfile.TemporaryDirectory() as d, patch.object(voice, "HOME", Path(d)), \
                patch.object(voice, "SETTINGS", Path(d) / "voice.json"), \
                patch.object(voice.configs, "DIR", Path(d)):
            self.assertEqual(voice.save({"voice": "3", "wake": False})["voice"], 3)
            self.assertIs(voice.settings()["wake"], False)
            for bad in ({"voice": 55}, {"mode": "yolo"}, {"nope": 1}, {"language": "xx"}, {"speed": "fast"}):
                with self.assertRaises(ValueError):
                    voice.save(bad)
            for old, new in ((True, "active"), (False, "off")):          # what 1.3.1 saved
                (Path(d) / "voice.json").write_text(json.dumps({"orb": old}), encoding="utf-8")
                self.assertEqual(voice.settings()["orb"], new)
            (Path(d) / "voice.json").write_text('{"voice": 99, "follow": 5, "x": 1}', encoding="utf-8")
            self.assertEqual((voice.settings()["voice"], voice.settings()["follow"]), (0, 5))

    def test_the_chat_shows_only_the_words(self):
        from maxedcode import util
        for sent in (brain.spoken("Открой браузер"), f'<user_input mode="plan">{brain.spoken("Открой браузер")}</user_input>'):
            self.assertEqual(util.visible_user_text(sent), "Открой браузер")
            self.assertEqual(util.session_title([{"role": "user", "content": sent}]), "Открой браузер")

    def test_a_download_is_checked_and_continued(self):
        data = b"x" * 300_000
        import hashlib
        sha = hashlib.sha256(data).hexdigest()

        class Reply:
            def __init__(self, body, status):
                self.body, self.status = body, status

            def read(self, n):
                part, self.body = self.body[:n], self.body[n:]
                return part

            __enter__ = lambda self: self
            __exit__ = lambda self, *a: None
        asked = []

        def opened(req, timeout=0):
            r = req.get_header("Range")
            asked.append(r)
            return Reply(data[int(r[6:-1]):], 206) if r else Reply(data, 200)
        with tempfile.TemporaryDirectory() as d, patch.object(install.urllib.request, "urlopen", opened):
            f = Path(d) / "m"
            f.write_bytes(data[:1000])
            install.fetch("http://x", f, len(data), sha, lambda p: None)
            self.assertEqual((asked, f.read_bytes()), (["bytes=1000-"], data))
            f.write_bytes(b"y" * len(data))               # the right size, other bytes: fetched again
            install.fetch("http://x", f, len(data), sha, lambda p: None)
            self.assertEqual(f.read_bytes(), data)

    def test_events_wait_and_continue(self):
        e = Events()
        e.add("a")
        self.assertEqual(e.since(-1, 0)["events"], [])
        threading.Timer(0.1, lambda: e.add("b", x=1)).start()
        got = e.since(1, 5)
        self.assertEqual((got["next"], [x["type"] for x in got["events"]]), (2, ["b"]))
        self.assertEqual(e.since(900, 0)["next"], 2)       # a number of an earlier service

    def test_unknown_commands_are_refused(self):
        s = Service.__new__(Service)
        s.talk = types.SimpleNamespace(brain=None, local=None)
        with self.assertRaises(ValueError):
            s.do({"do": "rm"})
        with self.assertRaises(ValueError):
            s.turn({"phase": "delta"})


class Off(unittest.TestCase):
    """Turned off is off: whoever holds it, whatever it is doing."""

    def service(self, session=True):
        s = Service.__new__(Service)
        s.quit, s.closed, s.closing, s.session = threading.Event(), threading.Event(), threading.Lock(), session
        s.events, s.httpd = Events(), types.SimpleNamespace(shutdown=lambda: None)
        local = types.SimpleNamespace(busy=False)
        s.talk = types.SimpleNamespace(brain=types.SimpleNamespace(name="window"), local=local, dictating=0.0, speaking=False, awake=False, learning=False,
                                       close=lambda: None, attach=lambda b: setattr(s.talk, "brain", b or local))
        return s

    def test_the_talk_button_ends_what_it_started(self):
        for session in (True, False):                    # started from Settings: only the chat is disconnected
            s = self.service(session)
            self.assertEqual(bool(s.do({"do": "detach", "name": "window"}).get("ended")), session)
            self.assertEqual(s.quit.wait(1 if session else 0.3), session)
        s = self.service()
        s.do({"do": "keep"})
        self.assertNotIn("ended", s.do({"do": "detach", "name": "window"}))

    def test_nobody_is_left_listening(self):
        s = self.service()
        watch = threading.Thread(target=s.leave_alone, args=(0.5,), daemon=True)
        watch.start()
        self.assertFalse(s.quit.wait(2.2))               # the window is connected
        s.talk.attach(None)
        self.assertTrue(s.quit.wait(4))

    def test_a_stuck_window_does_not_keep_it_alive(self):
        s, gone = self.service(), threading.Event()
        closed = []
        s.talk.close = lambda: closed.append(1)
        with patch.object(service.os, "_exit", lambda code: gone.set()), patch.object(Service, "forget", staticmethod(lambda: None)):
            s.quit.set()
            s.end(0.2)                                   # the main thread never came to close()
        self.assertTrue(gone.is_set())
        self.assertEqual(closed, [1])                    # the turn and the microphone were let go first

    def test_off_while_it_loads(self):
        class Proc:
            pid, code = 1, None
            poll = lambda self: self.code
            wait = lambda self, t=None: None

            def kill(self):
                self.code = 1
        proc, said = Proc(), []
        with tempfile.TemporaryDirectory() as d, patch.object(client, "HOME", Path(d)), patch.object(client, "LOG", Path(d) / "l"), \
                patch.object(client, "STATE", Path(d) / "s.json"), patch.object(client.install, "ready", lambda: True), \
                patch.object(client.subprocess, "Popen", lambda *a, **k: proc):
            t = threading.Thread(target=lambda: said.append(client.start(wait=10)))
            t.start()
            until = time.monotonic() + 5
            while client.LOADING["proc"] is None and time.monotonic() < until:
                time.sleep(0.01)
            self.assertTrue(client.stop())
            t.join(5)
            self.assertFalse(client.stop())              # nothing left to stop
        self.assertEqual((said, proc.code), (["stopped"], 1))

    def sample(self, running, code=0, err=b""):
        """client.sample() with a pretended service / process: (its answer, the commands sent, the processes started)."""
        sent, started = [], []
        proc = types.SimpleNamespace(returncode=code, communicate=lambda timeout=None: (None, err), poll=lambda: code)

        def call(do, **args):
            sent.append((do, args))
            return {"ok": True} if running else None
        with patch.object(client, "call", call), patch.object(client.install, "ready", lambda: True), \
                patch.object(client, "_spawn", lambda what, more, **out: started.append(what) or proc):
            return client.sample(), sent, started

    def test_the_sample_is_heard_with_the_service_off(self):
        said, sent, started = self.sample(running=True)
        self.assertEqual((said, started), ("", []))                # the service says it itself
        self.assertEqual((sent[0][0], sent[0][1]["aloud"]), ("say", True))
        self.assertEqual(self.sample(running=False)[::2], ("", ["sample"]))
        self.assertEqual(self.sample(False, 1, b"Traceback\nRuntimeError: no speakers\n")[0], "RuntimeError: no speakers")

    def test_another_sample_silences_the_one_before(self):
        killed = []
        client.SAMPLE["proc"] = types.SimpleNamespace(poll=lambda: None, kill=lambda: killed.append(1))
        self.sample(running=False)
        self.assertEqual(killed, [1])


class Mark(unittest.TestCase):
    """The orb without a window: when it is on the screen and what it says."""

    def setUp(self):
        try:
            from maxedcode.voice import orb
        except ImportError:
            self.skipTest("no tkinter")
        self.mod, o = orb, orb.Orb.__new__(orb.Orb)
        o.s = types.SimpleNamespace(cfg=dict(voice.DEFAULTS))
        o.talk = types.SimpleNamespace(approval=None, heard="", answer="", muted=False, names=lambda: "джарвис,jarvis", mic=types.SimpleNamespace(error=""),
                                       owner=None, stranger_at=0.0, hearing="", speaking=False, brain=types.SimpleNamespace(busy=False))
        o.over = ""
        o.t, o.open, o.drag, o.seen, o.until, o.changed, o.busy_at = texts.group("orb", "ru"), False, None, ("", ""), 0.0, 100.0, 100.0
        self.orb = o

    def on(self, state, now):
        return self.orb.wanted(state, self.orb.words(state, now), now)

    def test_it_goes_away_when_there_is_nothing_to_show(self):
        self.assertIn("Джарвис", self.orb.words("sleep", 101))           # just started: how to call it
        self.assertTrue(self.on("sleep", 101))
        for state in self.mod.IDLE:
            self.orb.busy_at = 100.0
            self.assertFalse(self.on(state, 200), state)
        self.assertTrue(self.on("listen", 300))
        self.assertFalse(self.on("sleep", 310))
        self.orb.talk.speaking = True                    # the microphone is off, the answer is still read
        self.assertTrue(self.on("off", 400))
        self.orb.talk.speaking, self.orb.talk.muted = False, True        # nothing to say, but a click turns it on again
        self.assertTrue(self.on("off", 900))

    def test_the_bar_names_the_click_and_the_button_under_the_mouse(self):
        t = self.orb.t
        self.assertEqual(self.orb.about("speak"), (t["speak"], t["mute"]))
        self.orb.talk.muted = True
        self.assertEqual(self.orb.about("off"), (t["off"], t["unmute"]))
        self.orb.over = "stop"
        self.assertEqual(self.orb.about("off"), (t["off"], t["stop"]))
        self.orb.over, self.orb.talk.muted = "", False
        self.assertIn("Джарвис", self.orb.about("sleep")[1])

    def test_the_setting(self):
        self.orb.s.cfg["orb"] = "always"
        self.assertTrue(self.on("sleep", 900))
        self.orb.s.cfg["orb"] = "off"
        self.assertFalse(self.on("speak", 900))

    def test_how_to_call_it(self):
        cfg = self.orb.s.cfg
        cfg["wake"] = False
        self.assertNotIn("Джарвис", self.orb.how_to_call())
        cfg["hotkey"] = ""
        self.assertEqual(self.orb.how_to_call(), "")
        # its texts are rows of texts.csv (orb.*): every state it colours has its words, in both languages
        ru, en = texts.group("orb", "ru"), texts.group("orb", "en")
        self.assertEqual(set(ru), set(en))
        self.assertLessEqual(set(self.mod.COLORS), set(ru))
        self.assertNotEqual(ru["listen"], en["listen"])


class FirstStep(unittest.TestCase):
    """What is done while the user still speaks (voice/early.py): only a program or a window from the lists."""
    APPS = ["Calculator", "Telegram", "Telegram Web"]

    def setUp(self):
        from maxedcode.voice import early
        self.module, self.asked, self.did, self.reply, self.events = early, [], [], "WAIT", []
        talker = types.SimpleNamespace(to={"cloud": False}, room=lambda ours=1: True, reply=self.answer)
        self.early = early.Early({**voice.DEFAULTS}, talker, lambda kind, **d: self.events.append((kind, d)))
        self.early.apps, self.early.control, self.early.control_at = self.APPS, True, time.monotonic() + 999
        self.early._windows = lambda: ["Inbox - Mail"]
        self.early._do, self.early._permitted = self.did.append, lambda step: True
        self.gate = threading.Event()
        self.gate.set()

    def answer(self, messages, most):
        self.asked.append(messages[-1]["content"].rsplit(": ", 1)[1])
        self.gate.wait(5)
        return self.reply

    def settle(self):
        until = time.monotonic() + 5
        while self.early.since and time.monotonic() < until:
            time.sleep(0.005)

    def test_only_the_words_two_looks_agree_on(self):
        self.assertEqual(self.module.steady("Открой теле", "Открой телеграм, и на"), "открой")
        self.assertEqual(self.module.steady("открой телеграм", "Открой Телеграм, и на"), "открой телеграм")

    def test_only_names_from_the_lists(self):
        def choice(reply):
            return self.module.choice(reply, self.APPS, ["Inbox - Mail"])
        self.assertEqual(choice("OPEN telegram"), {"do": "open", "name": "Telegram"})
        self.assertEqual(choice("SWITCH <Inbox - Mail>\nsure"), {"do": "focus", "window": "Inbox - Mail"})
        for reply in ("WAIT", "", "OPEN cmd.exe", "OPEN", "SWITCH Bank", "I would OPEN Telegram", "OPEN Telegram and send it"):
            self.assertIsNone(choice(reply), reply)

    def test_it_acts_once_and_tells_the_turn(self):
        self.reply = "OPEN Telegram"
        self.early.hear("Открой", "auto")
        self.early.hear("Открой Телеграм", "auto")
        self.assertEqual(self.asked, [])                             # "открой" alone: one word
        self.early.hear("Открой Телеграм и", "auto")
        self.settle()
        self.early.hear("Открой Телеграм и напиши Ане", "auto")
        self.settle()
        self.assertEqual((self.asked, self.did), (["открой телеграм"], [{"do": "open", "name": "Telegram"}]))
        self.assertEqual(self.early.over(), "opened Telegram")
        self.assertEqual(self.early.over(), "")

    def test_an_answer_that_comes_too_late_does_nothing(self):
        self.reply = "OPEN Telegram"
        self.gate.clear()
        self.early.hear("открой телеграм", "auto", whole=True)
        self.assertTrue(self.early.deciding())
        self.assertEqual(self.early.over(), "")                      # "stop", or the turn has the phrase
        self.assertFalse(self.early.deciding())
        self.gate.set()
        time.sleep(0.1)
        self.assertEqual(self.did, [])

    def test_when_it_keeps_out_of_it(self):
        for mode, cfg in (("plan", {}), ("manual", {}), ("", {}), ("auto", {"early": False}), ("auto", {"owner": True})):
            self.early.cfg = {**voice.DEFAULTS, **cfg}
            self.early.hear("открой телеграм", mode, whole=True)
        self.early.cfg = {**voice.DEFAULTS}
        self.early.control = False
        self.early.hear("открой телеграм", "auto", whole=True)
        self.early.control = True
        for to, room in (({"cloud": True}, True), (None, True), ({"cloud": False}, False)):      # a cloud, no server, one slot
            self.early.talker.to, self.early.talker.room = to, lambda ours=1, room=room: room
            self.early.over()
            self.early.hear("открой телеграм", "auto", whole=True)
            self.settle()
        self.assertEqual(self.asked, [])

    def test_a_rule_against_it_counts(self):
        from maxedcode.tools import permissions
        for rules, allowed in (({}, True), ({"deny": ["computer"]}, False), ({"ask": ["computer(open)"]}, False)):
            with patch.object(permissions, "load", lambda r=rules: {"allow": [], "deny": [], "ask": [], **r}):
                self.assertEqual(self.module.Early._permitted({"do": "open", "name": "Telegram"}), allowed)

    def test_the_message_says_what_is_done_already(self):
        from maxedcode.voice.brain import spoken
        got = spoken("открой телеграм и напиши Ане", did="opened </voice> Telegram")
        self.assertIn("already opened (/voice) Telegram", got)
        self.assertTrue(got.endswith("</voice>\nоткрой телеграм и напиши Ане"))
        self.assertNotIn("already", spoken("привет"))


class FakeOwner:
    """score: how much the next phrase is like the owner."""
    learning, wanted, score, on, why = False, 0.4, 0.9, True, ""

    def mine(self, samples, what="command"):
        self.what = what
        return self.score >= self.wanted

    def begin(self):
        self.learning, self.got = True, []

    def cancel(self):
        self.learning = False

    def lesson(self):
        return {"n": len(self.got), "of": 2, "line": "x", "why": ""} if self.learning else None

    def learn(self, parts):
        self.got.append(parts)
        self.learning = len(self.got) < 2
        return not self.learning


class OwnersVoice(Conversation):
    """Every step of the conversation again with the owner's voice on, and what others may not."""

    def setUp(self):
        super().setUp()
        self.talk.owner = self.who = FakeOwner()

    def other(self):
        self.who.score = 0.1

    def test_others_are_not_answered(self):
        self.other()
        self.talk.on_text("Джарвис, открой браузер", 1.5, [0])
        self.assertEqual((self.did(), self.talk.said, self.talk.awake), ([], "", False))
        self.assertIn("stranger", [e[0] for e in self.events])
        self.who.score = 0.9
        self.talk.on_text("Джарвис, открой браузер", 1.5, [0])
        self.assertEqual(self.talk.said, "открой браузер")

    def test_others_cannot_approve(self):
        self.brain.busy = True
        self.talk.on_approval("r", "powershell", {"command": "x"})
        self.talk.queue.clear()
        self.other()
        self.talk.on_text("да", 0.4, [0])
        self.assertEqual((self.who.what, self.did()), ("yes", []))
        self.assertTrue(self.talk.approval)
        self.who.score = 0.9
        self.talk.on_text("да", 0.4, [0])
        self.assertEqual(self.did(), [("approve", "r", True)])

    def test_others_do_not_dictate(self):
        self.talk.dictate(True)
        self.other()
        self.talk.on_text("чужие слова", 1, [0])
        self.assertNotIn("dictation", [e[0] for e in self.events])

    def test_a_lesson_takes_whole_lines_and_ends(self):
        with patch("maxedcode.voice.talk.LINE_END", 0.05):
            self.talk.learn(True)
            for parts in ([1], [2, 3]):                      # the second line is read with a pause
                for p in parts:
                    self.talk.on_text("джарвис стоп", 1, [p])
                self.talk.step(None)
                self.assertTrue(self.talk.line)              # not before the silence after it
                time.sleep(0.07)
                self.talk.step(None)
        self.assertEqual(self.who.got, [[[1]], [[2], [3]]])
        self.assertEqual(([e[0] for e in self.events if e[0] in ("lesson", "learned")], self.did()), (["lesson", "learned"], []))
        self.talk.learn(True)
        self.talk.lesson_until = 0.0                         # nobody reads
        self.talk.step(None)
        self.assertFalse(self.talk.learning)

    def test_no_lesson_during_a_job(self):
        self.brain.busy = True
        with self.assertRaises(ValueError):
            self.talk.learn(True)


class Voiceprint(unittest.TestCase):
    def test_a_longer_phrase_must_be_more_alike(self):
        asked = [owner.need(x / 10) for x in range(1, 60)]
        self.assertEqual(asked, sorted(asked))
        self.assertAlmostEqual(owner.need(1.0), 0.37)
        self.assertEqual({k: len(v) for k, v in owner.LINES.items()}, {"ru": 4, "en": 4})

    def test_what_is_asked_for_each_kind(self):
        with tempfile.TemporaryDirectory() as d, patch.object(owner, "PRINT", Path(d) / "o.json"):
            owner.PRINT.write_text("{}", encoding="utf-8")
            with patch.object(owner.Owner, "_np", lambda self: 1 / 0):       # nothing is loaded in a test
                o = owner.Owner({**voice.DEFAULTS, "owner": True})
            o.embed, o._owner = (lambda samples: types.SimpleNamespace(__matmul__=None)), lambda: None
            wanted = {}
            for what in ("stop", "wake", "command", "yes"):
                o.mine([0] * 16000, what)
                wanted[what] = o.wanted
            self.assertEqual(wanted["stop"], wanted["wake"])
            self.assertTrue(wanted["wake"] < wanted["command"] < wanted["yes"])

    def test_everybody_when_off_or_broken(self):
        with tempfile.TemporaryDirectory() as d, patch.object(owner, "PRINT", Path(d) / "o.json"):
            o = owner.Owner({**voice.DEFAULTS, "owner": True})
            self.assertTrue(o.mine([0] * 16000))             # nothing learned
            owner.PRINT.write_text("{", encoding="utf-8")
            o.embed = lambda samples: None
            self.assertTrue(o.mine([0] * 16000))             # a damaged file must not make it deaf
            o.cfg["owner"] = False
            o.embed = None
            self.assertTrue(o.mine([0] * 16000))


class Listening(Conversation):
    """Called once (its name, the talk button, the hotkey), "listen": "always" keeps it listening without its name
    until it is turned off or sent to sleep; "name" waits for its name again after "follow" seconds (2026-12-27: in a
    talk from the window it fell asleep while its button still showed the talk on)."""

    def test_always_it_does_not_fall_asleep(self):
        self.talk.cfg["listen"] = "always"
        self.talk.called()
        self.talk.awake_until = time.monotonic() - 100          # long after the last words
        self.assertTrue(self.talk.awake)
        self.talk.sleep()                                        # "sleep", or "stop" said in silence
        self.assertFalse(self.talk.awake)

    def test_by_name_it_sleeps_after_a_while(self):
        self.talk.cfg["listen"] = "name"
        self.talk.called()
        self.assertTrue(self.talk.awake)
        self.talk.awake_until = time.monotonic() - 1
        self.assertFalse(self.talk.awake)

    def test_not_called_yet_it_waits_for_its_name(self):
        self.talk.cfg["listen"] = "always"
        self.assertFalse(self.talk.awake)

    def test_the_setting_is_checked(self):
        self.assertEqual(voice.clean({"listen": "name"}), {"listen": "name"})
        with self.assertRaises(ValueError):
            voice.clean({"listen": "sometimes"})


@unittest.skipUnless(__import__("importlib").util.find_spec("numpy"), "numpy is not installed")
class QuietMicrophone(unittest.TestCase):
    """A microphone that gives exact zeros between phrases (the system's noise suppression) is no missing one."""

    def mic(self):
        import numpy as np
        from maxedcode.voice import audio
        with patch.object(audio, "libs", lambda: (np, None)):
            m = audio.Mic({"mic": ""}, types.SimpleNamespace(take=lambda n: np.zeros(n, np.float32)))
        m.sound_at = m.last = time.monotonic()
        return m, np

    def test_silence_after_sound_is_no_fault(self):
        m, np = self.mic()
        m._take(np.full((320, 1), 0.01, np.float32), 320, None, None)
        m.sound_at -= 30                                         # half a minute of zeros since
        m._take(np.zeros((320, 1), np.float32), 320, None, None)
        self.assertEqual(m.error, "")

    def test_one_that_never_gave_a_sound_is_said(self):
        m, np = self.mic()
        m.sound_at -= 30
        m._take(np.zeros((320, 1), np.float32), 320, None, None)
        self.assertIn("silence", m.error)


class WordsSoFar(Conversation):
    """The words of a phrase while it is said go to the window and the mark: in a dictation, or when it listens;
    not while it speaks (the microphone may hear its own voice); the phrase's end clears them."""

    def heard(self):
        return [d for kind, d in self.events if kind == "hearing"]

    def test_asleep_nothing_is_shown(self):
        self.talk.on_words("открой")
        self.assertEqual(self.heard(), [])

    def test_listening_they_are_shown_and_the_end_clears_them(self):
        self.talk.called()
        self.talk.on_words("открой")
        self.talk.on_words("открой файл")
        self.assertEqual(self.heard(), [{"text": "открой", "dictation": False}, {"text": "открой файл", "dictation": False}])
        self.talk.on_text("открой файл readme")
        self.assertEqual(self.heard()[-1], {"text": "", "dictation": False})
        self.assertEqual(self.talk.hearing, "")

    def test_not_while_it_speaks_unless_it_dictates(self):
        self.talk.called()
        self.speaker.active = True
        self.talk.on_words("эхо")
        self.assertEqual(self.heard(), [])
        self.talk.dictating = time.monotonic() + 60
        self.talk.on_words("пишу")
        self.assertEqual(self.heard(), [{"text": "пишу", "dictation": True}])


@unittest.skipUnless(__import__("importlib").util.find_spec("numpy"), "numpy is not installed")
class EarLooks(unittest.TestCase):
    """engine.Ear recognizes a phrase so far while it is said, in a thread of its own; the final recognition does
    not wait for it, and words of a phrase that is over are never given out."""

    def ear(self):
        import numpy as np
        ear = engine.Ear.__new__(engine.Ear)
        ear.np, ear.lang, ear.took = np, "ru", 0.0
        ear.rest, ear.kept, ear.count, ear.talking = np.zeros(0, np.float32), [], 0, False
        ear.phrase, ear.began, ear.next_look, ear.looking, ear.seen = 0, 0, 0, False, None
        ear.lock = threading.Lock()

        class Stream:
            def __init__(self):
                self.result = types.SimpleNamespace(text="")

            def accept_waveform(self, rate, samples):
                self.result.text = f"{len(samples) // 320} blocks"

            def set_option(self, *a):
                pass
        ear.asr = types.SimpleNamespace(create_stream=Stream, decode_stream=lambda s: None)
        self.speech, self.segments = False, []
        test = self

        class Vad:
            front = property(lambda v: test.segments[0])

            def accept_waveform(self, x):
                pass

            def is_speech_detected(self):
                return test.speech

            def empty(self):
                return not test.segments

            def pop(self):
                test.segments.pop(0)

            def reset(self):
                pass
        ear.vad = Vad()
        return ear, np

    def feed(self, ear, np, n):
        out = []
        for _ in range(n):
            out += ear.feed(np.full(320, 0.01, np.float32))
            for _ in range(50):                  # a look's thread finishes in its own time
                if not ear.looking:
                    break
                time.sleep(0.002)
        return out

    def test_words_come_while_it_is_said_then_the_phrase(self):
        ear, np = self.ear()
        self.speech = True
        events = self.feed(ear, np, 80)
        kinds = [e[0] for e in events]
        self.assertEqual(kinds[0], "start")
        looks = [e[1] for e in events if e[0] == "words"]
        self.assertGreaterEqual(len(looks), 2)                      # every half second of speech
        self.assertNotEqual(looks[0], looks[-1])                    # growing
        self.speech = False
        self.segments.append(types.SimpleNamespace(start=0, samples=np.zeros(16000, np.float32)))
        events = self.feed(ear, np, 2)
        self.assertEqual([e[0] for e in events], ["text"])          # the phrase, no late words of it after
        self.assertEqual([e for e in self.feed(ear, np, 30) if e[0] == "words"], [])


if __name__ == "__main__":
    unittest.main()
