"""Terminal shortcuts in any keyboard layout: Ctrl+P pressed as Ctrl+з opens the same palette, with the kitty protocol
and without it; typed text is never changed."""
import unittest
from unittest.mock import patch

import test_cli_audit_fixes as cli   # sets the temporary home before maxedcode is imported
from textual._xterm_parser import XTermParser
from textual.events import Key

from maxedcode.tui import keys
from maxedcode.tui.screens import CommandPalette
from maxedcode.tui.widgets import Prompt

setUpModule, tearDownModule = cli.setUpModule, cli.tearDownModule


class Letters(unittest.TestCase):
    def setUp(self):
        off = patch.object(keys.sys, "platform", "linux")   # the table, whatever layouts this computer has
        off.start()
        self.addCleanup(off.stop)

    def test_a_shortcut_is_read_by_its_key(self):
        for typed, meant in (("ctrl+з", "ctrl+p"), ("alt+п", "alt+g"), ("ctrl+shift+с", "ctrl+shift+c"),
                             ("ctrl+і", "ctrl+s"), ("ctrl+π", "ctrl+p"), ("ctrl+פ", "ctrl+p"), ("alt+ح", "alt+p"),
                             ("ctrl+პ", "ctrl+p"), ("ctrl+thai_character_sara_aa", "ctrl+k"),
                             ("ctrl+thai_character_mai_han_akat", "ctrl+y")):
            self.assertEqual(keys.latin_key(typed), meant, typed)

    def test_the_rest_stays(self):
        for key in ("з", "p", "ctrl+p", "ctrl+left", "shift+tab", "ctrl+shift+tab", "alt+enter", "f5", "ctrl+slash",
                    "ctrl+semicolon", "ctrl+ж", "ctrl+é", "ctrl+plus", "ctrl+@", "escape"):
            self.assertEqual(keys.latin_key(key), key)

    def test_every_layout_has_the_length_of_the_latin_one(self):
        self.assertEqual({len(row) for row in keys.LAYOUTS}, {len(keys.LATIN)})

    def test_windows_is_asked_first(self):
        with patch.object(keys.sys, "platform", "win32"), \
                patch.object(keys, "windows_letter", {"/": "q", "к": "k"}.get):
            self.assertEqual(keys.latin_key("ctrl+slash"), "ctrl+q")   # Hebrew
            self.assertEqual(keys.latin_key("ctrl+к"), "ctrl+k")       # Serbian, not the Russian R
            self.assertEqual(keys.latin_key("ctrl+з"), "ctrl+p")       # no such layout here: the table

    def test_alt_is_no_text(self):
        for event, key, character in ((Key("alt+p", "p"), "alt+p", None), (Key("alt+з", "з"), "alt+p", None),
                                      (Key("з", "з"), "з", "з"), (Key("ctrl+p", "\x10"), "ctrl+p", "\x10")):
            keys.normalize(event)
            self.assertEqual((event.key, event.character), (key, character))


class Terminal(cli.AppCase):
    @staticmethod
    def press(app, sequence):
        """What the terminal sends, through textual's own parser."""
        parser = XTermParser()
        for event in [*parser.feed(sequence), *parser.feed("")]:
            event.set_sender(app)
            app._driver.send_message(event)

    def test_the_palette_opens(self):
        async def body(app, pilot):
            field = app.query_one(Prompt)
            for sequence in ("\x1b[112;5u", "\x1b[1079;5u", "\x1b[1079;3u", "\x1bз", "\x1bp"):
                self.press(app, sequence)
                await self.until(pilot, lambda: isinstance(app.screen, CommandPalette))
                self.assertEqual(field.text, "", ascii(sequence))
                self.press(app, "\x1b[27u")
                await self.until(pilot, lambda: not isinstance(app.screen, CommandPalette))
        self.drive(body)

    def test_the_input_field_edits_and_types(self):
        async def body(app, pilot):
            field = app.query_one(Prompt)
            field.focus()
            self.press(app, "зсё")
            await self.until(pilot, lambda: field.text == "зсё")
            self.press(app, "\x1b[1094;5u")          # Ctrl+ц is Ctrl+W: delete the word
            await self.until(pilot, lambda: field.text == "")
        self.drive(body)


if __name__ == "__main__":
    unittest.main()
