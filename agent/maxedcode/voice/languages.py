"""The languages one can speak with it: which recognizer hears each, which voice speaks it, its own words and phrases.

Chosen by measurement (2026-12-23, phrases spoken by Supertonic and recognized back, long sentences / one-word commands):
Parakeet v3 98-100 % in 8 European languages in 0.33 s, GigaAM the best for Russian mixed with English terms,
SenseVoice 92-96 % / 100 % in Japanese and Korean in 0.2 s, Qwen3-ASR 82-100 % in Turkish, Arabic, Hindi, Indonesian and
Vietnamese in 1-1.6 s (told the language: without that it took short words for another one). Whisper turbo needed
2.5 s and repeated short words. Chinese could not be measured this way (no voice for it).

phrases.json holds what must work at once and without a model, for every language: stop, yes, no, and the ready
phrases. A user's own ~/.maxedcode/voice/phrases/<code>.json is laid over it, key by key.
"""
import json
import os
from contextlib import suppress
from functools import lru_cache
from pathlib import Path

# code: (its own name, recognizer, the name Qwen3-ASR wants)
LANGS = {
    "ru": ("Русский", "giga"), "en": ("English", "parakeet"), "uk": ("Українська", "parakeet"), "pl": ("Polski", "parakeet"),
    "de": ("Deutsch", "parakeet"), "fr": ("Français", "parakeet"), "es": ("Español", "parakeet"), "it": ("Italiano", "parakeet"),
    "pt": ("Português", "parakeet"), "nl": ("Nederlands", "parakeet"), "cs": ("Čeština", "parakeet"), "sk": ("Slovenčina", "parakeet"),
    "sl": ("Slovenščina", "parakeet"), "hr": ("Hrvatski", "parakeet"), "bg": ("Български", "parakeet"), "ro": ("Română", "parakeet"),
    "hu": ("Magyar", "parakeet"), "el": ("Ελληνικά", "parakeet"), "sv": ("Svenska", "parakeet"), "da": ("Dansk", "parakeet"),
    "fi": ("Suomi", "parakeet"), "et": ("Eesti", "parakeet"), "lv": ("Latviešu", "parakeet"), "lt": ("Lietuvių", "parakeet"),
    "tr": ("Türkçe", "qwen", "Turkish"), "ar": ("العربية", "qwen", "Arabic"), "hi": ("हिन्दी", "qwen", "Hindi"),
    "id": ("Bahasa Indonesia", "qwen", "Indonesian"), "vi": ("Tiếng Việt", "qwen", "Vietnamese"),
    "ja": ("日本語", "sense"), "ko": ("한국어", "sense"), "zh": ("中文", "sense"),
}
UNSPOKEN = {"zh"}                        # Supertonic does not speak it: the Windows voice does when it is installed
# How the recognizer was seen to write one-syllable words (it guesses the language from the sound alone). Only spellings
# that mean nothing else in that language; a "yeah" stays out of the yes: a cough is written so, too.
HEARD = {
    "de": {"yes": ["ya"]}, "nl": {"yes": ["ya"], "no": ["ne"]}, "sv": {"yes": ["ya", "joa"], "no": ["nee"]}, "da": {"yes": ["ya"], "no": ["nee"]},
    "lv": {"yes": ["ya"]}, "pl": {"no": ["nje"]}, "sk": {"no": ["nje"]}, "fr": {"no": ["não"]},
    "lt": {"yes": ["tejp", "teip", "tape"], "no": ["nie"]}, "fi": {"no": ["ej", "ay"]}, "et": {"no": ["ej", "ay"]}, "el": {"yes": ["ne"], "no": ["osi", "ohi"]},
}
# Languages written in letters of their own: a text without any of them is another language (English, as a rule)
SCRIPTS = {"ru": "Ѐ-ӿ", "uk": "Ѐ-ӿ", "bg": "Ѐ-ӿ", "el": "Ͱ-Ͽἀ-῿", "ar": "؀-ۿ", "hi": "ऀ-ॿ",
           "ja": "぀-ヿ一-鿿", "ko": "가-힣", "zh": "一-鿿"}


def system():
    """The language of the user's system, as a two-letter code."""
    if os.name == "nt":
        with suppress(Exception):
            import ctypes
            buf = ctypes.create_unicode_buffer(85)
            if ctypes.windll.kernel32.GetUserDefaultLocaleName(buf, 85):
                return buf.value.split("-")[0].lower()
    return (os.environ.get("LC_ALL") or os.environ.get("LANG") or "").split("_")[0].split(".")[0].lower()


def chosen(cfg):
    """The language spoken with it: the setting; else Russian when the window is in Russian, the system's, English."""
    lang = cfg.get("language")
    if lang in LANGS:
        return lang
    from . import language
    lang = "ru" if language() == "ru" else system()
    return lang if lang in LANGS else "en"


@lru_cache(maxsize=1)
def _shipped():
    return json.loads(Path(__file__).with_name("phrases.json").read_text(encoding="utf-8"))


def pack(lang):
    """{"stop", "bye", "yes", "nod", "no", "fill", "lead", "names": [words], "say": {name: phrase}} of a language."""
    from . import HOME
    base = _shipped()
    out = {**base["en"], **base.get(lang, {})}
    with suppress(OSError, ValueError, AttributeError):
        own = json.loads((HOME / "phrases" / f"{lang}.json").read_text(encoding="utf-8"))
        say = {k: v for k, v in (own.pop("say", None) or {}).items() if k in out["say"] and type(v) is type(out["say"][k])}
        out = {**out, **{k: v for k, v in own.items() if k in out and isinstance(v, list)}, "say": {**out["say"], **say}}
    return out


def of_text(text, lang):
    """The language to read a text in: `lang`, unless it has letters of its own and the text has none of them."""
    import re
    own = SCRIPTS.get(lang)
    return lang if not own or re.search(f"[{own}]", text) else "en"
