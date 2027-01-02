"""web_search and fetch_url.

The fetch timeout (AGENT_FETCH_TIMEOUT, 30 s) is a socket timeout: it limits silence, not the whole download,
so a long but live response still arrives. `no_fetch_timeout` turns it off. In Python a blocking urlopen
can't be interrupted from outside, so the open response is registered and closed on cancel — the same
effect as abort on a signal.
"""
import asyncio
import gzip
import html
import io
import json
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib
from contextlib import suppress

# A failed pip step during install must not kill the whole program: without the library only web_search
# stops working, with a clear message telling what to install.
try:
    from ddgs import DDGS
except ImportError:
    DDGS = None
# The engines this version of ddgs really asks: it switches one off when its page changed (Bing, Google, Yandex in
# 9.16), and then answers a request for it with its own mix. None: not known, every name is taken as it is.
WORKING = None
with suppress(Exception):
    from ddgs.engines import ENGINES
    WORKING = frozenset(ENGINES["text"]) or None

from ..settings.config import FETCH_MAX_CHARS, FETCH_TIMEOUT, NO_FETCH_TIMEOUT, SETTINGS, WEB_SEARCH_ENGINES
from ..shelltool import POSIX
from ..util import clip, save_full
from . import hidden, webfind, youtube

OPEN = {}          # url -> response, so an outside cancel can close it
# Asked at once; the answers are merged. One after another with ddgs's own "auto" first, a search waited 2 s for an engine that
# found nothing in 4 of 6 queries (2026-12-31); these three together answered all 6, in the time of the slowest one.
USUAL_ENGINES = ("yahoo", "bing", "google")
LAST_ENGINES = ("auto",)       # when none of them answers
ENGINE_WAIT = 6.0              # seconds for one round of engines
SECOND_WAIT = 1.0              # ... and for the others once one of them has answered
OPEN_PAGES = 4                 # pages of the top results that are read for the passages that answer the query
OPEN_WAIT = 4.0                # seconds for all of them together
PASSAGE_CHARS = 700            # of one page
PAGE_KEEP = 600                # seconds a page is kept: a second question to it costs no download
SEARCH_CHARS = 7000            # of one answer
PAGES = {}                     # url -> (time, text, links as html)
PDF_MAX_BYTES = 60_000_000     # a PDF is read whole or not at all
PDF_SECONDS = 20.0             # its pages after that are left out (a page takes about 0.1 s)
FETCH_MAX_BYTES = 10_000_000   # a page body at most; an endless or huge response no longer fills memory
TEXT_TYPES = ("json", "xml", "html", "javascript", "ecmascript", "yaml", "toml", "csv", "markdown", "x-sh",
              "x-python", "x-www-form-urlencoded")


def _decode(data, headers):
    """Body bytes -> text. Some servers (python.org) gzip the answer even without Accept-Encoding."""
    enc = (headers.get("Content-Encoding") or "").lower()
    with suppress(Exception):
        if "gzip" in enc or data[:2] == b"\x1f\x8b":
            data = gzip.decompress(data)
        elif "deflate" in enc:
            try:
                data = zlib.decompress(data)
            except zlib.error:
                data = zlib.decompress(data, -zlib.MAX_WBITS)   # raw deflate without the zlib header
    charset = headers.get_content_charset() if hasattr(headers, "get_content_charset") else None
    try:
        return data.decode(charset or "utf-8", "replace")
    except LookupError:
        return data.decode("utf-8", "replace")


# Menu/header/footer come first and ate the whole limit: the model saw only navigation and fetched again.
_DROP = re.compile(r"(?is)<(script|style|nav|header|footer|svg|noscript|aside|form|button|select|template|iframe|dialog)\b.*?</\1\s*>")
_BLOCK = re.compile(r"(?i)<(?:br|hr)\b[^>]*>|</?(?:p|div|li|ul|ol|tr|table|h[1-6]|section|article|main|blockquote|pre|dd|dt|figcaption)\b[^>]*>")


def _region(raw):
    """The page's own <main>, or its only <article>: menus, sidebars and footers stay out."""
    m = re.findall(r"(?is)<main\b[^>]*>(.*)</main>", raw)
    if len(m) == 1:
        return m[0]
    a = re.findall(r"(?is)<article\b[^>]*>(.*?)</article>", raw)
    return a[0] if len(a) == 1 else None


_TAG = re.compile(r"""<[a-zA-Z/!](?:"[^"]*"|'[^']*'|[^'">])*>""")
_PRE = re.compile(r"(?is)<pre\b[^>]*>(.*?)</pre\s*>")


def _text(raw):
    """Block tags become line breaks and table cells " | ": one line per row instead of one line per page.

    <pre> blocks keep their line breaks and indentation: collapsing whitespace turned
    "def f(x):\\n    if x:" into "def f(x):\\nif x:", and the model copied documentation code without indents."""
    blocks = []

    def keep(m):
        blocks.append(html.unescape(_TAG.sub("", m.group(1))).strip("\n"))
        return f"\n\x00{len(blocks) - 1}\x00\n"
    raw = _PRE.sub(keep, raw)
    raw = re.sub(r"(?i)</t[dh]\s*>", " | ", _BLOCK.sub("\n", raw))
    # Quoted attribute values may hold ">" (Wikipedia's data-mw JSON): a bare <[^>]+> left them as text.
    t = re.sub(r"[^\S\n]+", " ", html.unescape(_TAG.sub(" ", raw)))
    t = re.sub(r"(?:\| ?){2,}", "| ", t)                 # empty cells
    t = re.sub(r"\s*\n\s*", "\n", t)
    t = re.sub(r"\n\|(?= ?\n| ?$)", "", t).strip()      # a line that is only a cell border
    return re.sub(r"\x00(\d+)\x00", lambda m: blocks[int(m.group(1))], t) if blocks else t


UNSEEN = "[This page also holds text that its readers cannot see (the colour of the background, no size). It was left out.]"


def _clean(raw):
    title = re.search(r"(?is)<title\b[^>]*>(.*?)</title>", raw)
    title = re.sub(r"\s+", " ", html.unescape(title.group(1))).strip() if title else ""
    raw, unseen = hidden.drop_hidden(raw)
    body = _DROP.sub(" ", re.sub(r"(?is)<head\b.*?</head>", " ", raw, count=1))
    full = _text(body)
    region = _region(body)
    if region:
        part = _text(region)
        # A JS shell's <main> holds almost nothing: then the whole page is the better guess.
        if len(part) >= min(1500, len(full) // 3):
            full = part
    full = f"{title}\n{full}" if title and not full.startswith(title[:40]) else full
    return full + (f"\n{UNSEEN}" if unseen else "")


# A model page on Hugging Face is a JS app: the text holds only navigation. The API returns the same
# information (files with sizes, context, license) and the model card compactly.
HF_REPO = re.compile(r"^https?://(?:www\.)?huggingface\.co/(?!(?:api|models|datasets|spaces|docs|blog|papers|"
                     r"collections|organizations|settings|login|join|pricing|search|tasks)/)"
                     r"([\w.-]+/[\w.-]+)(?:/tree/[^?#]*)?/?(?:[?#].*)?$")


HF_SEARCH = re.compile(r"^https?://(?:www\.)?huggingface\.co/(?:api/)?models\?(?:.*&)?search=([^&#]+)")


def _gb(n):
    return f"{n / 1e9:.1f} GB" if n >= 1e8 else f"{n / 1e6:.1f} MB"


def _hf_model(repo, get):
    raw = get(f"https://huggingface.co/api/models/{repo}?blobs=true")
    if raw.startswith("Error"):
        return None
    try:
        meta = json.loads(raw)
    except ValueError:
        return None
    out = [f"[Hugging Face model {meta.get('id', repo)} — read via the HF API; page text is not needed]",
           f"pipeline: {meta.get('pipeline_tag')}; downloads (last 30 days): {meta.get('downloads')}; likes: {meta.get('likes')}; "
           f"updated: {str(meta.get('lastModified'))[:10]}; gated: {meta.get('gated')}",
           "tags: " + ", ".join(map(str, (meta.get("tags") or [])[:20]))]
    gguf = meta.get("gguf") or {}
    if gguf:
        out.append(f"gguf: architecture {gguf.get('architecture')}, context {gguf.get('context_length')}, "
                   f"parameters {gguf.get('total')}")
    files = [s for s in meta.get("siblings") or [] if s.get("rfilename")]
    if files:
        out.append(f"files ({len(files)}):")
        out += [f"  {s['rfilename']}  {_gb(s['size']) if s.get('size') else ''}".rstrip() for s in files[:60]]
    card = get(f"https://huggingface.co/{repo}/raw/main/README.md")
    if not card.startswith("Error"):
        card = re.sub(r"(?s)^---\n.*?\n---\n", "", card).strip()
        out += ["", "--- model card (README.md) ---", card[:6000] + ("\n…[model card cut]" if len(card) > 6000 else "")]
    return "\n".join(out)


def works(engine):
    return engine == "auto" or WORKING is None or engine in WORKING


def offered():
    """The engines the settings let a person pick: only the ones that would be asked."""
    return [e for e in WEB_SEARCH_ENGINES if works(e)]


def rounds(picked=None):
    """The engines, round by round: the one picked in the settings alone (it may be a choice of privacy), then the usual ones
    together (one that ddgs has switched off is one more draw of its mix: worth it, one draw often finds nothing), then
    what is left."""
    first = [picked] if picked in offered() and picked != "auto" else []
    return [r for r in (first, [e for e in USUAL_ENGINES if e not in first], list(LAST_ENGINES)) if r]


def _thread(call, *args):
    """call(*args) in a daemon thread -> a future. Not the default pool: a run that ends would wait for a page nobody needs."""
    loop = asyncio.get_running_loop()
    future = loop.create_future()

    def done(value, error):
        if not future.done():
            future.set_exception(error) if error else future.set_result(value)

    def work():
        value = error = None
        try:
            value = call(*args)
        except Exception as e:
            error = e
        with suppress(RuntimeError):            # the loop is closed: nobody waits any more
            loop.call_soon_threadsafe(done, value, error)
    threading.Thread(target=work, daemon=True).start()
    return future


async def _ask(engines, query):
    """One round -> (lists of results, last error). Once an engine has answered, the others get SECOND_WAIT more."""
    waiting = {_thread(lambda e=engine: DDGS().text(query, max_results=8, backend=e)): engine for engine in engines}
    lists, error, until = {}, None, time.monotonic() + ENGINE_WAIT
    while waiting and time.monotonic() < until:
        done, _ = await asyncio.wait(waiting, timeout=max(0.01, until - time.monotonic()), return_when=asyncio.FIRST_COMPLETED)
        for f in done:
            engine = waiting.pop(f)
            if f.exception():                   # ddgs says "No results found." with an exception too
                if error is None or "no results" in str(error).lower():
                    error = f.exception()
                continue
            found = with_address(f.result())
            if found:
                lists[engine] = found
                until = min(until, time.monotonic() + SECOND_WAIT)
    for f in waiting:
        f.cancel()
    return [lists[e] for e in engines if e in lists], error


async def _read_top(results, query):
    """{address: passages} of the first pages that open in time. The snippets alone sent the model to a page in every second
    search: another full model step for one number."""
    urls = [x["href"] for x in results[:OPEN_PAGES + 2] if webfind.public(x["href"])][:OPEN_PAGES]
    jobs = {_thread(_page, u, OPEN_WAIT): u for u in urls}
    if not jobs:
        return {}
    done, late = await asyncio.wait(jobs, timeout=OPEN_WAIT)
    for f in late:
        f.cancel()
    out = {}
    for f in done:
        if not f.exception() and not f.result()[0].startswith("Error") and not webfind.is_wall(f.result()[0]):
            text = webfind.passages(f.result()[0], query, PASSAGE_CHARS, count=2, size=350)
            if text:
                out[jobs[f]] = text
    return out


def with_address(results):
    """Results that link somewhere: an engine sometimes gives a relative redirect ("/go/v1/...") that opens nothing."""
    return [x for x in results or [] if str(x.get("href", "")).startswith(("http://", "https://"))]


async def search(query):
    if DDGS is None:
        return ("Error: web search is unavailable - the ddgs library is not installed in this Python. "
                "Fix: pip install ddgs (or run install.py again), then restart the program.")
    # An engine that refuses (a rate limit, a bot check) or finds nothing does not end the search while another one is left; at
    # the end a clear line instead of a traceback, otherwise a weak model gives up searching and goes looking on the disk.
    last_error = None
    for engines in rounds(SETTINGS.get("web_search")):
        lists, error = await _ask(engines, query)
        last_error = error or last_error
        if lists:
            found = webfind.merge(lists)
            read = await _read_top(found, query)
            return clip("\n\n".join(f"{x.get('title')}\n{x['href']}\n" + str(x.get("body") or "")[:300 if x["href"] in read else 600] +
                                    (f"\nFrom the page:\n{read[x['href']]}" if x["href"] in read else "") for x in found), SEARCH_CHARS)
    if last_error is not None and "no results" not in str(last_error).lower():
        return (f"Error: web search failed ({type(last_error).__name__}: {str(last_error)[:200]}). Retry once with "
                "other words, or fetch_url a known site directly (e.g. https://huggingface.co/api/models?search=NAME "
                "for AI models).")
    return f"Nothing found for: {query}. Try 2-4 different words (English names), or fetch_url the official site."


def _pdf(data, seconds=PDF_SECONDS):
    """The text of a PDF, page by page, or a line that starts with "Error"."""
    try:
        from pypdf import PdfReader
    except ImportError:
        return ""
    try:
        until, out = time.monotonic() + seconds, []
        reader = PdfReader(io.BytesIO(data))
        for n, page in enumerate(reader.pages, 1):
            if time.monotonic() > until:
                out.append(f"[pages {n}-{len(reader.pages)} were not read: it took too long]")
                break
            text = (page.extract_text() or "").strip()
            if text:
                out.append(f"[page {n}]\n{text}")
        total = len(reader.pages)
    except Exception as e:              # broken, or locked with a password
        return f"Error: fetch got a PDF that cannot be read: {type(e).__name__}: {str(e)[:200]}"
    if not out:
        return f"Error: fetch got a PDF of {total} pages without text: they are pictures (a scan)."
    return f"[PDF, {total} pages]\n" + "\n".join(out)


def _not_text(headers):
    """The Content-Type when the body is not text (PDF, archive, image, binary), else ""."""
    ctype = (headers.get("Content-Type") or "").split(";")[0].strip().lower()
    if not ctype or ctype.startswith("text/") or any(x in ctype for x in TEXT_TYPES):
        return ""
    return ctype


HEADERS = {"User-Agent": "Mozilla/5.0", "Accept": "text/html,application/xhtml+xml,application/json;q=0.9,text/plain;q=0.8,*/*;q=0.5",
           "Accept-Language": "en,ru;q=0.8,*;q=0.5", "Accept-Encoding": "gzip, deflate"}


def _get(u, timeout=None, key=None):
    """The text of an address, or a line that starts with "Error"."""
    # A socket timeout limits silence, not the whole download: a slow but live page still arrives,
    # a server that stopped answering no longer holds the turn forever (headless cannot cancel it).
    timeout = timeout or (None if NO_FETCH_TIMEOUT else FETCH_TIMEOUT)
    try:
        resp = urllib.request.urlopen(urllib.request.Request(u, headers=HEADERS), timeout=timeout)
    except Exception as e:
        return f"Error: fetch failed: {type(e).__name__}: {e}"
    if key:
        OPEN[key] = resp
    try:
        ctype = _not_text(resp.headers)
        if ctype == "application/pdf" or ctype and urllib.parse.urlsplit(u).path.lower().endswith(".pdf"):
            data = resp.read(PDF_MAX_BYTES + 1)
            text = _pdf(data, min(PDF_SECONDS, timeout or PDF_SECONDS)) if len(data) <= PDF_MAX_BYTES and b"%PDF" in data[:1024] else ""
            if text:
                return text
        if ctype:
            size = resp.headers.get("Content-Length") or "unknown"
            if POSIX:
                return (f"Error: fetch_url got {ctype} ({size} bytes), not a text page. Download it with bash "
                        f"(curl -L -o <file> <url>) and inspect the file with py_run.")
            return (f"Error: fetch_url got {ctype} ({size} bytes), not a text page. Download it with powershell "
                    f"(Invoke-WebRequest -Uri <url> -OutFile <file>) and inspect the file with py_run.")
        data = resp.read(FETCH_MAX_BYTES + 1)
        cut = len(data) > FETCH_MAX_BYTES
        text = _decode(data[:FETCH_MAX_BYTES], resp.headers)
        return text + (f"\n…[download stopped at {FETCH_MAX_BYTES // 1_000_000} MB]" if cut else "")
    except Exception as e:
        return f"Error: fetch stopped: {type(e).__name__}: {e}"
    finally:
        if key:
            OPEN.pop(key, None)
        with suppress(Exception):
            resp.close()


def _post(u, body, agent):
    """The answer of an address to a JSON body, or a line that starts with "Error"."""
    try:
        with urllib.request.urlopen(urllib.request.Request(u, data=body.encode(), headers={"Content-Type": "application/json", "User-Agent": agent}), timeout=15) as resp:
            return _decode(resp.read(FETCH_MAX_BYTES), resp.headers)
    except Exception as e:
        return f"Error: fetch failed: {type(e).__name__}: {e}"


def _page(url, timeout=None, key=None):
    """(text of a page, its html for the links). Kept for PAGE_KEEP seconds: search opens the top pages, and a question to
    one of them, or a second question, is answered without a download."""
    url = str(url or "")
    kept = PAGES.get(url)
    if kept and time.monotonic() - kept[0] < PAGE_KEEP:
        return kept[1], kept[2]
    get = lambda u: _get(u, timeout, key)
    text, raw = webfind.known_site(url, get) or youtube.read(url, get, _post), ""
    if text is None:
        raw = _get(url, timeout, key)
        if raw.startswith("Error: fetch"):
            return raw, ""
        # JSON (API responses) and a PDF's text don't go through HTML cleanup
        text = raw if raw.lstrip()[:1] in "[{" or not re.search(r"<\w+[^>]*>", raw[:5000]) else _clean(raw)
    while len(PAGES) >= 40:
        PAGES.pop(next(iter(PAGES)), None)
    PAGES[url] = (time.monotonic(), text, raw)
    return text, raw


# The site refuses programs, or the page is gone: the Internet Archive may have a copy (33 of 74 failed fetches)
_REFUSED = re.compile(r"HTTP Error (?:401|403|404|406|410|429|451|5\d\d)")


def _archive(url, error, key):
    """An archived copy of a public page that did not open, or the error."""
    if not _REFUSED.search(error) or not webfind.public(url) or "web.archive.org" in url:
        return error, ""
    raw = _get(webfind.archived(url), 15, key)
    if raw.startswith("Error"):
        return error + " There is no archived copy either: use another source from the search results.", ""
    return f"[The page itself did not open ({_REFUSED.search(error).group(0)}). This is its newest copy in the Internet Archive: it may be old.]\n" + _clean(raw), raw


async def fetch(url, find=None):
    """A page's text; with `find` only the passages that answer it and the links that lead further."""
    def f():
        repo = HF_REPO.match(str(url or ""))
        if repo:
            with suppress(Exception):
                summary = _hf_model(repo.group(1), lambda u: _get(u, None, url))
                if summary:
                    return clip(summary)
        search = HF_SEARCH.match(str(url or ""))
        if search:
            with suppress(Exception):
                found = json.loads(_get(f"https://huggingface.co/api/models?search={search.group(1)}"
                                        "&sort=downloads&limit=15", None, url))
                return clip("\n".join([f"[Hugging Face models matching '{urllib.parse.unquote_plus(search.group(1))}', "
                                       "most downloaded first; fetch_url https://huggingface.co/<id> for files and card]"]
                                      + [f"{m.get('id')}  downloads {m.get('downloads')}  likes {m.get('likes')}  "
                                         f"updated {str(m.get('lastModified') or m.get('createdAt'))[:10]}"
                                         for m in found]) if found else "No Hugging Face models found.")
        text, raw = _page(url, None, url)
        if text.startswith("Error: fetch") or webfind.is_wall(text):
            text, raw = _archive(str(url), text if text.startswith("Error") else
                                 "Error: fetch failed: HTTP Error 403: the site shows a check for robots instead of the page.", url)
            if text.startswith("Error"):
                return text
        question = str(find or "").strip()
        if question and len(text) > 2500:
            got = webfind.passages(text, question, 4000)
            more = webfind.links(raw, str(url), question, 8) if raw else []
            tail = ("\n\nLinks on this page that fit:\n" + "\n".join(more)) if more else ""
            if got:
                return f"[passages about \"{question[:80]}\"; the page has {len(text):,} characters, fetch_url without find gives it whole]\n{got}{tail}"
            return f"[no word of \"{question[:80]}\" is on this page ({len(text):,} characters). It starts so:]\n{text[:1500]}{tail}"
        if raw and len(text) < 1500:            # an index, or a page drawn by a script: the way on is in its links
            more = webfind.links(raw, str(url), question, 25)
            text += ("\n\nLinks on this page:\n" + "\n".join(more)) if more else ""
        if len(text) > FETCH_MAX_CHARS:
            # Room for the marker: a result over the tool output limit was cut a second time.
            keep = FETCH_MAX_CHARS - 400
            head = keep * 2 // 3            # a page's end is more often links and references than its start
            full = save_full(text)
            return text[:head] + f"\n…[middle cut: {len(text)} chars total; fetch_url with find=\"words\" gives the passages about them" + \
                (f"; full text saved to {full}" if full else "") + "]\n" + text[-(keep - head):]
        return text
    return await asyncio.to_thread(f)


def cancel(url):
    """Close an in-flight fetch: the turn was aborted, so this request must not keep hanging."""
    resp = OPEN.pop(str(url), None)
    if resp is None:
        return False
    with suppress(Exception):
        resp.close()
    return True
