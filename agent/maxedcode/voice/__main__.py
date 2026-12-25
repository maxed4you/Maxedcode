"""python -m maxedcode.voice [run | start | stop | status | install [--json] | remove | learn | forget]"""
import json
import sys
import time

from . import client, install, language, owner, save

RU = {"packages": "Пакеты", "vad": "Детектор речи", "tts": "Голос",
      **{k: "Распознавание речи" for k in install.ASR}, "unpack": "распаковка",
      "first": "Первый запуск: скачаю распознавание и голос, около {mb} МБ. Всё работает на этом компьютере.",
      "on": "Джарвис слушает. Скажи «Джарвис» или нажми {key}. Остановить: maxed voice stop", "off": "Остановлен.",
      "none": "Не запущен.", "gone": "Пакеты и модели удалены.",
      "speaker": "Модель голоса", "read": "Прочитай вслух", "short": "слишком коротко, ещё раз", "other": "не похоже на прошлую фразу, ещё раз",
      "learned": "Голос выучен: теперь отвечаю только тебе. Отвечать всем: maxed voice forget", "forgot": "Голос забыт: отвечаю всем.",
      "unlearned": "Голос не выучен: я ничего не услышал."}
EN = {"packages": "Packages", "vad": "Speech detector", "tts": "Voice",
      **{k: "Speech recognition" for k in install.ASR}, "unpack": "unpacking",
      "first": "First start: downloading recognition and the voice, about {mb} MB. Everything runs on this PC.",
      "on": "Jarvis is listening. Say \"Jarvis\" or press {key}. To stop: maxed voice stop", "off": "Stopped.",
      "none": "Not running.", "gone": "Packages and models removed.",
      "speaker": "Voice model", "read": "Read aloud", "short": "too short, once more", "other": "unlike the line before, once more",
      "learned": "Your voice is learned: only you are answered now. To answer everybody: maxed voice forget", "forgot": "The voice is forgotten: everybody is answered.",
      "unlearned": "The voice was not learned: nothing was heard."}


def teller(as_json=False):
    """Prints how far a download is."""
    t, last = RU if language() == "ru" else EN, [None]

    def say(what, part):
        step = (what, int(part * 100))
        if step == last[0]:
            return
        last[0] = step
        if as_json:
            print(json.dumps({"what": what, "part": round(part, 3)}), flush=True)
        else:
            name, _, more = what.partition(" ")
            print(f"\r{t.get(name, name)}{', ' + t[more] if more else ''}: {step[1]:3}%   ", end="" if part < 1 else "\n", flush=True)
    return say


def learn(t):
    """The lines to read, one after another."""
    error = client.learn(teller())
    if error:
        print(error)
        return 1
    shown = None
    while lesson := (live := client.call("status") or {}).get("lesson"):
        if (step := (lesson["n"], lesson["why"])) != shown:
            shown = step
            why = f" ({t[lesson['why']]})" if lesson["why"] else ""
            print(f"{lesson['n'] + 1}/{lesson['of']} {t['read']}{why}: {lesson['line']}", flush=True)
        time.sleep(0.3)
    done = bool(live.get("learned"))
    print(t["learned" if done else "unlearned"])
    return 0 if done else 1


def main(argv):
    what = argv[0] if argv else "start"
    t = RU if language() == "ru" else EN
    if what == "run":
        from .service import main as serve
        return serve()
    if what == "stop":
        print(t["off"] if client.stop() else t["none"])
        return 0
    if what == "status":
        print(json.dumps(client.status(), ensure_ascii=False, indent=2))
        return 0
    if what == "remove":
        client.stop()
        install.remove()
        print(t["gone"])
        return 0
    if what == "forget":
        owner.forget()
        if client.call("settings", values={"owner": False}) is None:
            save({"owner": False})
        print(t["forgot"])
        return 0
    if what not in ("start", "install", "learn"):
        print(__doc__, file=sys.stderr)
        return 2
    try:
        if not install.ready():
            if "--json" not in argv:
                print(t["first"].format(mb=install.need()))
            install.install(teller("--json" in argv))
    except (OSError, RuntimeError) as e:
        print(json.dumps({"error": str(e)}) if "--json" in argv else f"\n{e}", flush=True)
        return 1
    if what == "install":
        return 0
    if what == "learn":
        try:
            return learn(t)
        except (OSError, RuntimeError) as e:
            print(f"\n{e}")
            return 1
    error = client.start()
    print(error or t["on"].format(key=client.settings()["hotkey"] or "-"))
    return 1 if error else 0


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        if stream is not None and hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main(sys.argv[1:]))
