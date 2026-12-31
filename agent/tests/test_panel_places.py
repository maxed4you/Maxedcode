"""The window's file explorer: drives and the user's folders, hidden files of Windows, a folder that cannot be read."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from maxedcode.webapp import places, server  # noqa: E402


def names(answer):
    return [item["name"] for item in answer["items"]]


class PanelPlacesTests(unittest.TestCase):
    def test_places(self):
        found = places.places()
        drives = [d["path"] for d in found["drives"]]
        here = os.path.splitdrive(os.path.abspath(__file__))[0] + "\\" if os.name == "nt" else "/"
        assert here in drives, drives
        assert all(d["total"] is None or 0 <= d["free"] <= d["total"] for d in found["drives"])
        assert found["folders"][0] == {"key": "home", "path": str(Path.home())}

    def test_hidden(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name in ("b.txt", "A.txt", ".dot", "system.sys"):
                (Path(tmp) / name).write_text("x")
            (Path(tmp) / "zdir").mkdir()
            (Path(tmp) / "node_modules").mkdir()
            shown = ["zdir", "A.txt", "b.txt", "system.sys"]
            if os.name == "nt":
                subprocess.run(["attrib", "+h", str(Path(tmp) / "system.sys")], check=True)
                shown.remove("system.sys")
            assert names(server.list_dir(tmp, tmp)) == shown
            assert len(names(server.list_dir(tmp, tmp, hidden=True))) == 6

    def test_unreadable_and_huge(self):
        with tempfile.TemporaryDirectory() as tmp:
            gone = server.list_dir(str(Path(tmp) / "gone"), tmp)
            assert gone["items"] == [] and gone["error"]
            assert server.list_dir(tmp, tmp)["error"] == ""
            for n in range(5):
                (Path(tmp) / f"{n}.txt").touch()
            with mock.patch.object(server, "MOST_ROWS", 3):
                cut = server.list_dir(tmp, tmp)
            assert names(cut) == ["0.txt", "1.txt", "2.txt"] and cut["more"] == 2


if __name__ == "__main__":
    unittest.main()
