"""Voice: what a phrase means, what is said aloud, the conversation's steps. No microphone, no models, no packages."""
import json
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from maxedcode import voice
from maxedcode.voice import brain, install, text as tx
from maxedcode.voice.service import Events, Service
from maxedcode.voice.talk import SPOKEN_LIMIT, Talk

NAMES = voice.DEFAULTS["word"]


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


class FakeSpeaker:
    np = None

    def __init__(self):
        self.said, self.active, self.now = [], False, ""

    def play(self, samples, rate, text=""):
        if text:
            self.said.append(text)

    def saying(self, within=1.5):
        return self.now

    def duck(self, on):
        self.ducked = on

    def stop(self):
        self.active, self.now = False, ""

    def tick(self):
        pass

    close = tick


class FakeBrain:
    name = ""

    def __init__(self):
        self.busy, self.did, self.seen = False, [], time.monotonic()

    def start(self, text):
        self.busy = True
        self.did.append(("start", text))

    def steer(self, text):
        self.did.append(("steer", text))

    def stop(self):
        self.did.append(("stop",))

    def approve(self, rid, ok):
        self.did.append(("approve", rid, ok))

    def warm(self):
        self.did.append(("warm",))

    def tick(self):
        pass

    close = new_chat = tick


class Conversation(unittest.TestCase):
    def setUp(self):
        cfg = {**voice.DEFAULTS, "sounds": False, "pause": 0.4}
        mic = types.SimpleNamespace(error="", level=0.0, open=lambda: None, close=lambda: None)
        self.ear = types.SimpleNamespace(talking=False, feed=lambda f: [], reset=lambda: None)
        self.speaker, self.events = FakeSpeaker(), []
        self.talk = Talk(cfg, mic, self.ear, None, self.speaker, lambda kind, **d: self.events.append((kind, d)))
        self.talk.local = self.talk.brain = self.brain = FakeBrain()

    def queued(self):
        return [t for g, t in self.talk.queue if g == self.talk.gen]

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

    def test_a_new_request_during_the_answer_goes_into_the_turn(self):
        self.talk.submit("погода")
        self.talk.on_delta("Сегодня облачно. Завтра ")
        self.speaker.now = "Сегодня облачно."
        self.talk.on_text("А в Кракове какая?")
        self.talk.step(None)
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

    def test_a_window_that_went_away_is_let_go(self):
        self.talk.attach(brain.Remote("window", lambda *a, **k: None))
        self.talk.brain.seen -= 60
        self.talk.step(None)
        self.assertIs(self.talk.brain, self.talk.local)


class Files(unittest.TestCase):
    def test_settings_are_checked(self):
        with tempfile.TemporaryDirectory() as d, patch.object(voice, "HOME", Path(d)), \
                patch.object(voice, "SETTINGS", Path(d) / "settings.json"):
            self.assertEqual(voice.save({"voice": "3", "wake": False})["voice"], 3)
            self.assertIs(voice.settings()["wake"], False)
            for bad in ({"voice": 55}, {"mode": "yolo"}, {"nope": 1}, {"word": " , "}, {"speed": "fast"}):
                with self.assertRaises(ValueError):
                    voice.save(bad)
            (Path(d) / "settings.json").write_text('{"voice": 99, "follow": 5, "x": 1}', encoding="utf-8")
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


if __name__ == "__main__":
    unittest.main()
