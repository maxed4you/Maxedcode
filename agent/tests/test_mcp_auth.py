"""OAuth sign-in for MCP servers (tools/mcp_auth.py): which entries sign in that way, the tokens kept encrypted in
the data folder, the page the browser comes back to, a turn of the window that is not signed in, the window's list."""
import asyncio
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
_HOME = tempfile.TemporaryDirectory(prefix="maxedcode-mcp-auth-tests-")
os.environ.setdefault("AGENT_HOME", _HOME.name)        # never the real ~/.maxedcode

from maxedcode.tools import mcp_auth  # noqa: E402

try:
    import mcp  # noqa: F401
    HAS_MCP = True
except ImportError:
    HAS_MCP = False


def picks_scopes():
    """mcp 2.4 and newer let the program choose the scopes; an install updated from before may still have an older one."""
    if not HAS_MCP:
        return False
    import inspect
    from mcp.client.auth import OAuthClientProvider
    return "select_scopes" in inspect.signature(OAuthClientProvider).parameters


class Entries(unittest.TestCase):
    def test_oauth_as_a_word_or_with_scopes_and_nothing_else(self):
        self.assertEqual(mcp_auth.scopes({"url": "https://x", "auth": "oauth"}), [])
        self.assertEqual(mcp_auth.scopes({"url": "https://x", "auth": {"type": "oauth", "scopes": ["read"]}}), ["read"])
        self.assertIsNone(mcp_auth.scopes({"url": "https://x"}))
        self.assertIsNone(mcp_auth.scopes({"command": "npx", "args": []}))
        self.assertIsNone(mcp_auth.provider("x", {"command": "npx", "auth": "oauth"}, True))   # no address: no sign-in


@unittest.skipUnless(HAS_MCP, "the mcp package is not installed")
class Tokens(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        p = patch.object(mcp_auth, "FOLDER", Path(self.tmp.name) / "mcp-auth")
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)

    def test_they_are_kept_unreadable_and_come_back(self):
        from mcp.shared.auth import OAuthToken
        storage = mcp_auth._storage("sentry")
        self.assertFalse(mcp_auth.signed_in("sentry"))
        asyncio.run(storage.set_tokens(OAuthToken(access_token="secret-123", token_type="Bearer", refresh_token="r-9")))
        self.assertTrue(mcp_auth.signed_in("sentry"))
        self.assertEqual(asyncio.run(storage.get_tokens()).access_token, "secret-123")
        raw = next(Path(self.tmp.name, "mcp-auth").iterdir()).read_bytes()
        if os.name == "nt":
            self.assertNotIn(b"secret-123", raw)          # DPAPI
        mcp_auth.forget("sentry")
        self.assertFalse(mcp_auth.signed_in("sentry"))

    def test_a_turn_without_tokens_says_how_to_sign_in(self):
        auth = mcp_auth.provider("sentry", {"url": "https://mcp.example/mcp", "auth": "oauth"}, interactive=False)
        with self.assertRaisesRegex(RuntimeError, "/mcp login sentry"):
            asyncio.run(auth.context.redirect_handler("https://auth.example/authorize"))


@unittest.skipUnless(HAS_MCP, "the mcp package is not installed")
class OlderPackage(unittest.TestCase):
    def test_an_mcp_without_select_scopes_still_signs_in(self):
        class Older:
            def __init__(self, server_url, client_metadata, storage, redirect_handler=None, callback_handler=None):
                self.metadata = client_metadata
        with patch("mcp.client.auth.OAuthClientProvider", Older):
            auth = mcp_auth.provider("x", {"url": "https://mcp.example/mcp", "auth": {"type": "oauth", "scopes": ["read"]}}, False)
        self.assertEqual(auth.metadata.scope, "read")


@unittest.skipUnless(picks_scopes(), "needs mcp 2.4 or newer")
class Scopes(unittest.TestCase):
    def pick(self, entry, offered, every):
        from types import SimpleNamespace
        auth = mcp_auth.provider("x", {"url": "https://mcp.example/mcp", **entry}, interactive=False)
        auth.context.oauth_metadata = SimpleNamespace(scopes_supported=every)
        return asyncio.run(auth._select_scopes_callback(offered))

    def test_every_scope_of_the_sign_in_service_is_never_asked_for(self):
        every = ["org:read", "org:admin", "project:write", "offline_access"]
        self.assertEqual(self.pick({"auth": "oauth"}, every, every), ["offline_access"])

    def test_what_the_server_asks_for_or_the_entry_names_is(self):
        every = ["org:read", "org:admin", "offline_access"]
        self.assertEqual(self.pick({"auth": "oauth"}, ["org:read"], every), ["org:read"])
        self.assertEqual(self.pick({"auth": {"type": "oauth", "scopes": ["mine"]}}, every, every), ["mine"])


class Errors(unittest.TestCase):
    def test_the_error_line_wins_over_a_warning_printed_after_it(self):
        from maxedcode.webapp.server import last_error
        stderr = ("Traceback (most recent call last):\n  File x\nValueError: MCP sentry: access_denied\n"
                  "C:/py/anyio/streams/memory.py:207: ResourceWarning: Unclosed <MemoryObjectSendStream>\n"
                  "  warnings.warn(\n")
        self.assertEqual(last_error(stderr, 1), "ValueError: MCP sentry: access_denied")
        self.assertEqual(last_error("", 3), "exit 3")


class BackFromTheBrowser(unittest.TestCase):
    def test_the_code_is_taken_and_the_tab_is_told(self):
        callback = mcp_auth._Callback()
        callback.start()
        try:
            with urllib.request.urlopen(mcp_auth.CALLBACK + "?code=abc&state=s1", timeout=10) as r:
                page = r.read().decode("utf-8")
        finally:
            callback.stop()
        self.assertTrue(callback.done.is_set())
        self.assertEqual((callback.result["code"], callback.result["state"]), ("abc", "s1"))
        self.assertIn("maxedcode", page)


@unittest.skipIf(sys.version_info < (3, 11), "no ExceptionGroup before Python 3.11")
class Status(unittest.TestCase):
    def test_the_reason_inside_a_task_group_is_shown(self):
        from maxedcode.tools.mcp import first_cause
        inner = RuntimeError("not signed in: /mcp login sentry")
        self.assertIs(first_cause(ExceptionGroup("unhandled errors in a TaskGroup", [ExceptionGroup("x", [inner])])), inner)
        self.assertIs(first_cause(inner), inner)


@unittest.skipUnless(HAS_MCP, "the mcp package is not installed")
class Connecting(unittest.TestCase):
    """With the installed mcp package, whichever 2.x it is: Client(auth=...) came with 2.4, and before it no server
    of Settings -> MCP connected."""

    def status(self, config):
        from maxedcode.tools.mcp import MCP

        async def run():
            mcp = MCP()
            mcp.start("demo", config)
            for _ in range(300):
                await asyncio.sleep(0.05)
                if not mcp.srv["demo"]["status"].startswith("connecting"):
                    break
            found = mcp.srv["demo"]["status"], [t.name for t in mcp.srv["demo"]["tools"]]
            mcp.stop("demo")
            await asyncio.sleep(0.3)
            return found
        return asyncio.run(run())

    def test_a_program_gives_its_tools(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            file = Path(d, "server.py")
            file.write_text("from mcp.server import MCPServer\ns = MCPServer('demo')\n"
                            "@s.tool()\ndef ping(x: str) -> str:\n    return x\ns.run()\n", encoding="utf-8")
            self.assertEqual(self.status({"command": sys.executable, "args": [str(file)]}), ("ok, tools: 1", ["ping"]))

    def test_an_address_gets_the_headers_of_mcp_json(self):
        from http.server import BaseHTTPRequestHandler, HTTPServer
        seen = []

        class Refuses(BaseHTTPRequestHandler):
            def do_POST(self):
                seen.append(self.headers.get("X-Key"))
                self.rfile.read(int(self.headers.get("Content-Length") or 0))
                self.send_response(403)
                self.send_header("Content-Length", "0")
                self.end_headers()
            do_GET = do_POST

            def log_message(self, *args):
                pass
        server = HTTPServer(("127.0.0.1", 0), Refuses)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            status, _ = self.status({"url": f"http://127.0.0.1:{server.server_port}/mcp", "headers": {"X-Key": "k1"}})
        finally:
            server.shutdown()
            server.server_close()
        self.assertTrue(status.startswith("error"), status)
        self.assertNotIn("TypeError", status)
        self.assertEqual(set(seen), {"k1"})


class WindowList(unittest.TestCase):
    def test_an_oauth_server_shows_whether_it_is_signed_in(self):
        from maxedcode.webapp import appcli
        with tempfile.TemporaryDirectory() as d:
            file = Path(d, "mcp.json")
            file.write_text(json.dumps({"mcpServers": {
                "grafana": {"url": "https://mcp.grafana.com/mcp", "auth": {"type": "oauth", "scopes": []}},
                "devtools": {"command": "npx", "args": ["-y", "chrome-devtools-mcp@latest"]}}}), encoding="utf-8")
            with patch.object(appcli, "MCP_FILE", file), patch.object(mcp_auth, "signed_in", lambda name: name == "grafana"):
                rows = {r["name"]: r for r in appcli.mcp_servers()}
        self.assertEqual((rows["grafana"]["oauth"], rows["grafana"]["signedIn"]), (True, True))
        self.assertEqual((rows["devtools"]["oauth"], rows["devtools"]["command"]),
                         (False, "npx -y chrome-devtools-mcp@latest"))


if __name__ == "__main__":
    unittest.main()
