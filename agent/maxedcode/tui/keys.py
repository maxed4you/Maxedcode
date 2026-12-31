"""Shortcuts work in any keyboard layout: Ctrl+P pressed in a Russian one arrives as Ctrl+з and is read as Ctrl+P."""
import ctypes
import sys
import unicodedata
from contextlib import suppress

LATIN = "qwertyuiopasdfghjklzxcvbnm"
# What the same 26 keys type in other layouts; the first layout that has a letter wins.
# Only for Linux, macOS and a terminal over SSH: Windows is asked about the layouts it really has.
LAYOUTS = ("йцукенгшщзфывапролдячсмить",    # Russian, Ukrainian, Belarusian
           "        ў  і              ",
           ";ςερτυθιοπασδφγηξκλζχψωβνμ",    # Greek
           "/'קראטוןםפשדגכעיחלךזסבהנמצ",    # Hebrew
           "ضصثقفغعهخحشسيبلاتنمئءؤرﻻىة",    # Arabic
           "ქწერტყუიოპასდფგჰჯკლზხცვბნმ",    # Georgian
           "\u0e46\u0e44\u0e33\u0e1e\u0e30\u0e31\u0e35\u0e23\u0e19\u0e22"    # Thai
           "\u0e1f\u0e2b\u0e01\u0e14\u0e40\u0e49\u0e48\u0e32\u0e2a"
           "\u0e1c\u0e1b\u0e41\u0e2d\u0e34\u0e37\u0e17")
TABLE = {}
for _row in LAYOUTS:
    for _char, _letter in zip(_row, LATIN):
        if not _char.isascii():
            TABLE.setdefault(_char, _letter)

# Characters on a letter's key whose textual name is not their Unicode one: Hebrew Q and W, Greek Q, Thai Y
SIGNS = {"slash": "/", "apostrophe": "'", "semicolon": ";", "thai_character_mai_han_akat": "\u0e31"}
MODIFIERS = {"ctrl", "alt", "super", "hyper", "meta"}


def windows_letter(char):
    """The Latin letter of the key that types char in a layout of this Windows; None when no layout types it.
    The layout in use goes first; a sign is looked up only there, in the others it has a key of its own."""
    user32 = ctypes.WinDLL("user32")
    user32.GetForegroundWindow.restype = user32.GetKeyboardLayout.restype = ctypes.c_void_p
    user32.GetWindowThreadProcessId.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
    user32.VkKeyScanExW.argtypes, user32.VkKeyScanExW.restype = [ctypes.c_wchar, ctypes.c_void_p], ctypes.c_short
    layouts = [user32.GetKeyboardLayout(user32.GetWindowThreadProcessId(user32.GetForegroundWindow(), None))]
    if not char.isascii():
        found = (ctypes.c_void_p * 64)()
        layouts += found[:user32.GetKeyboardLayoutList(64, found)]
    for layout in layouts:
        code = user32.VkKeyScanExW(char, layout)   # low byte: the key, high byte: Shift 1, Ctrl 2, Alt 4; -1: none
        if code != -1 and not code >> 8 & 6 and 0x41 <= code & 0xFF <= 0x5A:
            return chr(code & 0xFF).lower()
    return None


def latin_letter(char):
    """The Latin letter on the key that types char in another layout, None when there is none."""
    if sys.platform == "win32":
        with suppress(OSError, ctypes.ArgumentError):
            if letter := windows_letter(char):
                return letter
    return TABLE.get(char)


def latin_key(key):
    """A shortcut by its Latin letter: ctrl+з -> ctrl+p. Typed text and Latin letters stay as they are."""
    *modifiers, name = key.split("+")
    if not MODIFIERS.intersection(modifiers) or name.isascii() and len(name) == 1:
        return key
    char = SIGNS.get(name, name)
    if len(char) > 1:   # textual names a character that is no letter (Thai vowels): thai_character_sara_aa
        try:
            char = unicodedata.lookup(name.replace("_", " "))
        except KeyError:
            return key  # left, enter, f5 ...
    letter = latin_letter(char.lower()) if len(char.lower()) == 1 else None
    return "+".join([*modifiers, letter]) if letter else key


def normalize(event):
    """Make a key press a shortcut whatever the layout is. A terminal without the kitty protocol sends Alt+P as
    Esc and "p": textual keeps the "p" as typed text, and the input would take it before the shortcut is found."""
    event.key = latin_key(event.key)
    if event.key.startswith("alt+") and event.is_printable:
        event.character = None
