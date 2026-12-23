"""The app window's composer: attachments in a message (app.js), how they reach the model, the image route's caching."""
import json
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from maxedcode import util  # noqa: E402
from maxedcode.webapp import server  # noqa: E402

APP_JS = Path(server.__file__).parent / "static" / "app.js"
PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 16


def js_part(src, start):
    """One top-level function of app.js: from its first line to the closing brace at the same indent."""
    m = re.search(r"^  function " + start + r"\(.*?^  }\n", src, re.S | re.M) or \
        re.search(r"^  function " + start + r"\(.*}\n", src, re.M)
    return m.group(0)


@unittest.skipUnless(shutil.which("node"), "node is not installed")
class MessageText(unittest.TestCase):
    """joinMessage writes a message's attachments, splitMessage reads them back."""

    def js(self, code):
        src = APP_JS.read_text(encoding="utf-8")
        parts = [re.search(r"^  var THUMB = .*$", src, re.M).group(0), re.search(r"^  var ABS_PATH = .*$", src, re.M).group(0)]
        parts += [js_part(src, f) for f in ("splitQuotes", "baseName", "fileRef", "refFile", "joinMessage", "splitMessage")]
        r = subprocess.run(["node", "-e", "\n".join(parts) + "\nconsole.log(JSON.stringify(" + code + "))"],
                           capture_output=True, text=True, encoding="utf-8", timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    FILES = [{"path": r"C:\my pics\a b.png", "name": "a b.png"}, {"path": r"C:\x\notes.md", "name": "notes.md"},
             {"path": r"C:\x\one, two.txt", "name": "one, two.txt"},
             {"path": r"C:\att\ab\data.csv", "name": "data.csv", "size": 10, "sha": "ea14f99c0011"}]

    def test_references_follow_the_text(self):
        text = self.js(f"joinMessage('/plan look', [], {json.dumps(self.FILES)})")
        lines = text.split("\n")
        self.assertEqual(lines[:4], ["/plan look", r'"C:\my pics\a b.png"', r"@C:\x\notes.md", r'@"C:\x\one, two.txt"'])
        self.assertTrue(lines[4].startswith('[File "data.csv" (10 bytes, sha256:ea14f99c): verbatim read-only copy'))

    def test_round_trip(self):
        got = self.js(f"splitMessage(joinMessage('look\\nhere', ['said\\nbefore'], {json.dumps(self.FILES)}))")
        self.assertEqual((got["text"], got["quotes"]), ("look\nhere", ["said\nbefore"]))
        self.assertEqual([(f["path"], f["name"]) for f in got["files"]], [(f["path"], f["name"]) for f in self.FILES])
        again = self.js(f"joinMessage({json.dumps(got['text'])}, {json.dumps(got['quotes'])}, {json.dumps(got['files'])})")
        self.assertEqual(again, self.js(f"joinMessage('look\\nhere', ['said\\nbefore'], {json.dumps(self.FILES)})"))

    def test_command_stays_first_with_a_quote(self):
        self.assertEqual(self.js("joinMessage('/plan why?', ['it is so'], [])"), "/plan > it is so\n\nwhy?")

    def test_what_the_user_wrote_is_left_alone(self):
        for text in ('see "a.png" and @here', "@someone", '"quoted words"', '```\n"C:\\x\\a.png"\n```', 'open "C:\\x\\a.png" please'):
            got = self.js(f"splitMessage({json.dumps(text)})")
            self.assertEqual((got["text"], got["files"]), (text, []))


class Images(unittest.TestCase):
    def test_uploaded_image_reaches_the_model_as_a_picture(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "with space" / "shot 1.png"
            p.parent.mkdir()
            p.write_bytes(PNG)
            text = f'what is "this"?\n"{p}"'
            content = util.build_content(text, text)
            self.assertEqual([c["type"] for c in content], ["text", "image_url"])

    def test_only_uploaded_copies_are_cached(self):
        with tempfile.TemporaryDirectory() as d:
            with patch.object(server, "ATTACHMENTS", Path(d) / "att"):
                self.assertIn("immutable", server.raw_headers(str(Path(d) / "att" / "ab" / "x.png"))["Cache-Control"])
                self.assertEqual(server.raw_headers(str(Path(d) / "x.png")), {})
                self.assertEqual(server.raw_headers(str(Path(d) / "att" / ".." / "x.png")), {})
                self.assertEqual(server.raw_headers(None), {})


class ChatTitle(unittest.TestCase):
    """The title of a chat is its words, not the paths of what was attached."""

    def title(self, text):
        return util.session_title([{"role": "user", "content": text}])

    def test_attachments_are_left_out(self):
        self.assertEqual(self.title('look at this\n"C:\\Users\\me\\a b.png"\n@C:/x/data.csv\n'
                                    '[File "n.md" (33 bytes, sha256:ab): verbatim read-only copy saved at "C:\\\\n.md". Read it.]'),
                         "look at this")

    def test_only_attachments_give_their_names(self):
        self.assertEqual(self.title('"C:\\Users\\me\\a b.png"\n@/home/me/data.csv'), "a b.png, data.csv")

    def test_a_path_inside_the_text_is_its_name(self):
        self.assertEqual(self.title('compare "C:\\pics\\one.png" with "/tmp/two.png"'), "compare one.png with two.png")

    def test_other_quotes_stay(self):
        self.assertEqual(self.title('rename "foo" to "bar" in @app.py'), 'rename "foo" to "bar" in @app.py')


if __name__ == "__main__":
    unittest.main()
