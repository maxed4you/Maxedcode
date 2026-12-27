"""The app window's composer: how a message's attachments reach the model, the image route's caching, chat titles.
Writing and reading the attachments is tested in ui/ (message-format.spec.ts)."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from maxedcode import util  # noqa: E402
from maxedcode.webapp import server  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"\0" * 16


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
