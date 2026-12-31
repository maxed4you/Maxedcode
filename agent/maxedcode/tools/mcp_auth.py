"""Sign-in for MCP servers that ask for OAuth ("auth": "oauth", or {"type": "oauth", "scopes": [...]}, in
configs/mcp.json): the browser opens the server's own sign-in page once, the person allows maxedcode there, and the
tokens are kept for the next starts (the MCP package refreshes them by itself).

The tokens are secrets: they live in the data folder (config.HOME/mcp-auth), encrypted with DPAPI on Windows, in a
file only the user can read elsewhere; never in configs/. Only a sign-in the person starts opens the browser (the
terminal at its start, Settings -> MCP servers -> Sign in, /mcp login); a turn of the window that finds no tokens
says how to sign in instead of waiting for a browser nobody watches.
"""
import asyncio
import inspect
import json
import os
import re
import threading
import webbrowser
from contextlib import suppress
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlsplit

from ..settings.config import HOME

PORT = 47813                                    # the sign-in page sends the browser back here
CALLBACK = f"http://127.0.0.1:{PORT}/callback"
WAIT = 300                                      # seconds the person has to sign in
FOLDER = HOME / "mcp-auth"


def scopes(c):
    """The scopes a server's entry asks for ([] for any), or None when it does not sign in with OAuth."""
    auth = c.get("auth") if isinstance(c, dict) else None
    if auth == "oauth":
        return []
    if isinstance(auth, dict) and auth.get("type") == "oauth":
        return [str(s) for s in auth.get("scopes") or []]
    return None


def _file(name):
    return FOLDER / (re.sub(r"[^\w.-]", "_", name) + ".auth")


def _load(name):
    with suppress(Exception):
        data = _file(name).read_bytes()
        if os.name == "nt":
            from ..models import cloud
            data = cloud._dpapi_unprotect(data)
        return json.loads(data.decode("utf-8"))
    return {}


def _save(name, data):
    from ..models import cloud
    raw = json.dumps(data).encode("utf-8")
    if os.name == "nt":
        cloud._atomic_write(_file(name), cloud._dpapi_protect(raw))
    else:
        cloud._private_write(_file(name), raw)


def signed_in(name):
    return bool(_load(name).get("tokens"))


def log_failure(name, error):
    """The whole story of a sign-in that did not work, for the person or the agent to read. -> the log file."""
    import time
    import traceback
    file = HOME / ("mcp-" + re.sub(r"[^\w.-]", "_", name) + ".log")      # no backslash inside an f-string: Python 3.10, 3.11
    with suppress(OSError):
        HOME.mkdir(parents=True, exist_ok=True)
        with open(file, "a", encoding="utf-8") as f:
            f.write(f"--- {time.strftime('%Y-%m-%d %H:%M:%S')} sign-in failed\n")
            f.write("".join(traceback.format_exception(error)))
    return file


def forget(name):
    with suppress(OSError):
        _file(name).unlink()


def _storage(name):
    """The MCP package's TokenStorage over the encrypted file of one server."""
    from mcp.client.auth import TokenStorage
    from mcp.shared.auth import OAuthClientInformationFull, OAuthToken

    class Tokens(TokenStorage):
        async def get_tokens(self):
            d = _load(name).get("tokens")
            return OAuthToken.model_validate(d) if d else None

        async def set_tokens(self, tokens):
            d = _load(name)
            d["tokens"] = tokens.model_dump(mode="json", exclude_none=True)
            _save(name, d)

        async def get_client_info(self):
            d = _load(name).get("client")
            return OAuthClientInformationFull.model_validate(d) if d else None

        async def set_client_info(self, client_info):
            d = _load(name)
            d["client"] = client_info.model_dump(mode="json", exclude_none=True)
            _save(name, d)
    return Tokens()


def _page_text(key):
    """A line for the browser tab after the sign-in, in the window's language (texts.csv)."""
    from ..settings import texts
    lang = "en"
    with suppress(Exception):
        from ..voice import language
        lang = language()
    return texts.text(key, lang)


class _Callback:
    """The one-time page the server's sign-in sends the browser back to, with the code."""

    def __init__(self):
        self.result, self.done, self.server = None, threading.Event(), None

    def start(self):
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                url = urlsplit(self.path)
                if url.path != "/callback":
                    self.send_response(404)
                    self.end_headers()
                    return
                q = parse_qs(url.query)
                outer.result = {k: (q.get(k) or [""])[0] for k in ("code", "state", "error", "iss")}
                body = _page_text("mcp.signedIn" if outer.result["code"] else "mcp.signInFailed").encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                outer.done.set()

            def log_message(self, *args):
                pass
        self.server = HTTPServer(("127.0.0.1", PORT), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()


def provider(name, c, interactive, say=None):
    """The httpx auth of a server's connection (None when it does not sign in with OAuth). interactive: the browser
    may open for a sign-in; otherwise a missing sign-in is an error that says how to sign in."""
    wanted = scopes(c)
    if wanted is None or not c.get("url"):
        return None
    from mcp.client.auth import OAuthClientProvider
    from mcp.shared.auth import AuthorizationCodeResult, OAuthClientMetadata
    meta = OAuthClientMetadata(client_name="maxedcode", redirect_uris=[CALLBACK], grant_types=["authorization_code", "refresh_token"],
                               response_types=["code"], token_endpoint_auth_method="none", scope=" ".join(wanted) or None)
    callback = _Callback()

    async def open_page(url):
        if not interactive:
            raise RuntimeError(f"not signed in: /mcp login {name}, or Settings -> MCP servers -> Sign in")
        callback.start()
        if say:
            say(f"MCP {name}: sign in in the browser (opened now): {url}")
        webbrowser.open(url)

    async def wait_code():
        try:
            await asyncio.to_thread(callback.done.wait, WAIT)
        finally:
            callback.stop()
        got = callback.result or {}
        if not got.get("code"):
            raise RuntimeError(f"MCP {name}: the sign-in did not finish ({got.get('error') or 'no answer in time'})")
        return AuthorizationCodeResult(code=got["code"], state=got.get("state") or None, iss=got.get("iss") or None)
    holder = {}

    async def pick_scopes(offered):
        # The entry's own scopes; else what the server offers, unless that is every scope its sign-in service knows
        # (the MCP package's deprecated fallback when a server names none: Sentry, Grafana) - a sign-in service may
        # refuse that, so then none are asked for and it gives its defaults (offline_access stays: refresh tokens)
        if wanted:
            return wanted
        meta = holder["auth"].context.oauth_metadata
        every = {str(s) for s in (meta.scopes_supported or [])} - {"offline_access"} if meta else set()
        if every and every <= set(offered):
            return [s for s in offered if s == "offline_access"]
        return offered
    # select_scopes came with mcp 2.4; an update leaves an older 2.x in place, and that one signs in without it
    extra = {"select_scopes": pick_scopes} if "select_scopes" in inspect.signature(OAuthClientProvider).parameters else {}
    holder["auth"] = OAuthClientProvider(c["url"], meta, _storage(name), redirect_handler=open_page,
                                         callback_handler=wait_code, **extra)
    return holder["auth"]


async def login(name, c, say=None):
    """Signs in to one server now (the browser opens when it has no tokens yet). -> the number of its tools."""
    from .mcp import web_client
    async with web_client(c["url"], c.get("headers"), provider(name, c, True, say)) as client:
        return len((await client.list_tools()).tools)
