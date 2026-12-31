"""What the web tools do with what they got: several engines' results as one list, the passages of a page that answer a question,
the links worth following, and addresses that have a better source than their page (GitHub, PyPI, npm). No network here."""
import html
import ipaddress
import json
import math
import re
from urllib.parse import parse_qsl, unquote, urlencode, urljoin, urlsplit, urlunsplit

_TRACKING = re.compile(r"(?i)^(?:utm_\w+|gclid|fbclid|msclkid|yclid|ref|ref_src|srsltid|guccounter|guce_\w+)$")
_WORD = re.compile(r"[^\W_]+(?:[.+#-][^\W_]+)*[+#]*", re.UNICODE)
_STOP = frozenset("a an and are as at be by for from how in is it of on or that the this to was what when where which who why with do does can "
                  "и в во на по с со из за от до для как что это или не ли у о об при чем где когда кто какая какой какие есть".split())


def page_key(url):
    """One page under its several addresses: no scheme, www, tracking parameters, fragment or closing slash."""
    p = urlsplit(url)
    query = urlencode([(k, v) for k, v in parse_qsl(p.query) if not _TRACKING.match(k)])
    host = p.netloc.lower().removeprefix("www.").removeprefix("m.")
    return host + unquote(p.path).rstrip("/").lower() + ("?" + query if query else "")


def merge(lists, limit=8):
    """Results of several engines as one list: a page more engines rank high comes first (reciprocal rank fusion); at most
    two pages of one site among the first ones, so that one site does not fill the list."""
    score, first = {}, {}
    for results in lists:
        for rank, x in enumerate(results):
            key = page_key(x["href"])
            score[key] = score.get(key, 0) + 1 / (10 + rank)
            if key not in first:
                first[key] = dict(x)
            elif len(str(x.get("body") or "")) > len(str(first[key].get("body") or "")):
                first[key]["body"] = x["body"]
    out, later, sites = [], [], {}
    for key in sorted(score, key=score.get, reverse=True):
        site = key.split("/")[0]
        sites[site] = sites.get(site, 0) + 1
        (out if sites[site] <= 2 else later).append(first[key])
    return (out + later)[:limit]


def public(url):
    """An address on the internet (not this PC or the home network): only such a page is opened on its own or looked up in an archive."""
    p = urlsplit(str(url))
    host = (p.hostname or "").lower()
    if p.scheme not in ("http", "https") or not host or p.username or p.password:
        return False
    try:
        return ipaddress.ip_address(host).is_global
    except ValueError:
        return "." in host and not host.endswith((".local", ".lan", ".home", ".internal", ".localhost", ".invalid", ".test"))


def stem(word):
    """A word without its ending, roughly: "температура" and "температуры", "install" and "installing" are one word."""
    w = word.lower().replace("ё", "е")
    if any(c.isdigit() for c in w) or len(w) < 5:
        return w
    return w[:max(4, len(w) - (3 if len(w) > 7 else 2))]


def words(text):
    return [w.lower() for w in _WORD.findall(text or "")]


def _blocks(text, size=500):
    """The text in pieces of about `size` characters, cut at line ends; a heading stays with what follows it."""
    out, now = [], ""
    for line in (text or "").split("\n"):
        while len(line) > size * 2:                    # one endless line: cut at a sentence or a space
            at = max(line.rfind(". ", 0, size), line.rfind(" ", 0, size)) + 1 or size
            out.append((now + "\n" + line[:at]).strip("\n") if now else line[:at])
            now, line = "", line[at:]
        if len(now) + len(line) > size and len(now) > size // 4:
            out.append(now)
            now = line
        else:
            now = f"{now}\n{line}" if now else line
    return out + ([now] if now.strip() else [])


_WALL = re.compile(r"(?i)bot check|captcha|are you (?:a )?(?:human|robot)|verify (?:that )?you are|just a moment|enable javascript|unusual traffic|access denied|"
                   r"проверка браузера|вы не робот")


def is_wall(text):
    """A page that is only a check for robots, not the page asked for."""
    return len(text or "") < 1500 and bool(_WALL.search(text or ""))


def _menu(block):
    """A block of short lines without a number or a sentence: a site's menu, not an answer."""
    lines = [x.strip() for x in block.split("\n") if x.strip()]
    return len(lines) > 4 and sum(len(x) < 40 for x in lines) > 0.8 * len(lines) and not re.search(r"\d|[|=:;{]|\.(?:\s|$)", block)


def passages(text, question, limit=3000, count=6, size=500):
    """The pieces of a page that answer the question (BM25 over its blocks), in the page's order, or "" when no word of it occurs.
    A block's neighbour is taken too when it is as good: a table's rows, a list."""
    asked = {stem(w) for w in words(question) if w not in _STOP}
    blocks = _blocks(text, size)
    if not asked or not blocks:
        return ""
    names = set(re.findall(r"--?[A-Za-z][\w-]+|\w+(?:[_.]\w+)+", question))
    bags = []
    for b in blocks:
        bag = {}
        for w in words(b):
            s = stem(w)
            if s in asked:
                bag[s] = bag.get(s, 0) + 1
        bags.append(bag)
    n, mean = len(blocks), sum(map(len, blocks)) / len(blocks)
    idf = {w: math.log(1 + (n - k + 0.5) / (k + 0.5)) for w in asked for k in [sum(w in b for b in bags)]}
    score = []
    for i, bag in enumerate(bags):
        norm = 1.2 * (0.25 + 0.75 * len(blocks[i]) / mean)
        s = sum(idf[w] * k * 2.2 / (k + norm) for w, k in bag.items())
        s *= 1 + 0.5 * len(bag) / len(asked)        # a block with all the words beats one that repeats a single word
        s *= 1 + 0.5 * sum(name in blocks[i] for name in names)      # wait_for, app.run, --draft: the name itself
        score.append(s * 0.3 if _menu(blocks[i]) else s)
    best = max(score)
    if best <= 0:
        return ""
    picked, used = set(), 0
    for i in sorted(range(n), key=lambda i: -score[i]):
        if len(picked) >= count or score[i] < best * 0.35:
            break
        if used + len(blocks[i]) > limit and picked:
            continue
        picked.add(i)
        used += len(blocks[i])
    out, last = [], None
    for i in sorted(picked):
        if last is not None and i != last + 1:
            out.append("…")
        out.append(blocks[i].strip("\n"))
        last = i
    return "\n".join(out)[:limit]


_LINK = re.compile(r"(?is)<a\b[^>]*?\bhref\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+))[^>]*>(.*?)</a\s*>")


def links(raw, base, question="", limit=12):
    """Links of a page as "text: address": those whose words fit the question first. fetch_url returned text only, so the
    way from an index to the right page had to be guessed (17 of 74 failed fetches were guessed addresses that do not exist)."""
    asked = {stem(w) for w in words(question) if w not in _STOP}
    seen, out = {page_key(base)}, []
    for n, m in enumerate(_LINK.finditer(raw)):
        text = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]*>", " ", m.group(4)))).strip()
        try:
            url = urljoin(base, html.unescape(m.group(1) or m.group(2) or m.group(3) or "").strip())
            key = page_key(url)
        except ValueError:
            continue
        if not url.startswith(("http://", "https://")) or key in seen or not 2 < len(text) <= 120:
            continue
        seen.add(key)
        fits = len(asked & {stem(w) for w in words(text + " " + re.sub(r"[/_-]", " ", urlsplit(url).path))})
        out.append((-fits, n, f"{text}: {urlsplit(url)._replace(fragment='').geturl()}"))
        if len(out) > 2000:
            break
    if asked and any(f for f, _, _ in out):
        out = [x for x in out if x[0]]
    return [x for _, _, x in sorted(out)[:limit]]


# ---------------------------------------------------------------- addresses with a better source

_GITHUB = re.compile(r"^https?://(?:www\.)?github\.com/([\w.-]+)/([\w.-]+?)(?:\.git)?(?:/(.*?))?/?(?:[?#].*)?$")
_NOT_A_REPO = {"topics", "search", "features", "orgs", "marketplace", "sponsors", "settings", "login", "about", "collections", "trending", "apps", "users"}
_PYPI = re.compile(r"^https?://pypi\.org/(?:project|simple)/([\w.-]+)(?:/([\w.+!-]+))?/?(?:[?#].*)?$")
_NPM = re.compile(r"^https?://(?:www\.)?npmjs\.com/package/((?:@[\w.-]+/)?[\w.-]+)(?:/v/([\w.+-]+))?/?(?:[?#].*)?$")


def _cut(text, n):
    text = str(text or "").strip()
    return text if len(text) <= n else text[:n].rstrip() + "\n…[cut]"


def _json(text):
    if str(text).startswith("Error"):
        return None
    try:
        return json.loads(text)
    except ValueError:
        return None


def known_site(url, get):
    """The text of a page taken from the site's own API, or None: these pages are mostly menus, or hidden behind scripts.
    get(address) -> text or "Error...". Any surprise in an answer means None: the page itself is read then."""
    url = str(url or "")
    try:
        m = _GITHUB.match(url)
        if m and m.group(1).lower() not in _NOT_A_REPO:
            return _github(m.group(1), m.group(2), m.group(3) or "", get)
        m = _PYPI.match(url)
        if m:
            return _pypi(m.group(1), m.group(2), get)
        m = _NPM.match(url)
        if m:
            return _npm(m.group(1), m.group(2), get)
    except (AttributeError, KeyError, TypeError, ValueError, IndexError):
        return None
    return None


def _github(owner, repo, rest, get):
    api, parts = f"https://api.github.com/repos/{owner}/{repo}", rest.split("/")
    if parts[0] in ("blob", "raw") and len(parts) > 2:
        text = get(f"https://raw.githubusercontent.com/{owner}/{repo}/{'/'.join(parts[1:])}")
        return None if text.startswith("Error") else f"[GitHub file {owner}/{repo}/{'/'.join(parts[2:])}]\n{text}"
    if parts[0] in ("issues", "pull", "discussions") and len(parts) > 1 and parts[1].isdigit() and parts[0] != "discussions":
        o = _json(get(f"{api}/issues/{parts[1]}"))
        if not o:
            return None
        out = [f"[GitHub {'pull request' if o.get('pull_request') else 'issue'} {owner}/{repo}#{parts[1]}] {o['title']}",
               f"state: {o['state']}; by {o['user']['login']}; opened {o['created_at'][:10]}; comments: {o['comments']}", "", _cut(o.get("body"), 4000)]
        for c in (_json(get(f"{api}/issues/{parts[1]}/comments?per_page=30")) or [])[-12:]:
            out += ["", f"--- {c['user']['login']}, {c['created_at'][:10]}:", _cut(c.get("body"), 1200)]
        return "\n".join(out)
    if parts[0] == "releases":
        got = _json(get(f"{api}/releases?per_page=5"))
        if not got:
            return None
        out = [f"[GitHub releases of {owner}/{repo}, newest first]"]
        for r in got:
            files = ", ".join(f"{a['name']} ({a['size'] / 1e6:.1f} MB)" for a in (r.get("assets") or [])[:20])
            out += ["", f"## {r['tag_name']} {r.get('name') or ''} ({str(r.get('published_at'))[:10]}{', pre-release' if r.get('prerelease') else ''})",
                    _cut(r.get("body"), 1800), f"files: {files}" if files else ""]
        return "\n".join(out)
    if parts[0] == "tree" and len(parts) > 2:
        got = _json(get(f"{api}/contents/{'/'.join(parts[2:])}?ref={parts[1]}"))
        if not isinstance(got, list):
            return None
        return f"[GitHub folder {owner}/{repo}/{'/'.join(parts[2:])}]\n" + "\n".join(x["name"] + ("/" if x["type"] == "dir" else f"  {x['size']} B") for x in got[:300])
    if parts[0]:
        return None
    o = _json(get(api))
    if not o:
        return None
    listing = _json(get(f"{api}/contents")) or []
    out = [f"[GitHub repository {o['full_name']}, read through its API]", str(o.get("description") or ""),
           f"stars: {o['stargazers_count']}; language: {o.get('language')}; licence: {(o.get('license') or {}).get('spdx_id')}; "
           f"last push: {str(o.get('pushed_at'))[:10]}; default branch: {o['default_branch']}{'; ARCHIVED' if o.get('archived') else ''}",
           "files: " + ", ".join(x["name"] + ("/" if x["type"] == "dir" else "") for x in listing[:60])]
    readme = next((x["name"] for x in listing if x["name"].lower().startswith("readme")), "")
    if readme:
        text = get(f"https://raw.githubusercontent.com/{owner}/{repo}/{o['default_branch']}/{readme}")
        if not text.startswith("Error"):
            out += ["", f"--- {readme} ---", text]
    return "\n".join(out)


def _pypi(name, version, get):
    o = _json(get(f"https://pypi.org/pypi/{name}/{version + '/' if version else ''}json"))
    if not o:
        return None
    i, files = o["info"], o.get("urls") or []
    out = [f"[PyPI {i['name']} {i['version']}, released {str((files or [{}])[0].get('upload_time'))[:10]}] {i.get('summary') or ''}",
           f"requires Python: {i.get('requires_python') or 'any'}; licence: {i.get('license_expression') or _cut(i.get('license'), 60) or 'not named'}",
           "requires: " + (", ".join((i.get("requires_dist") or [])[:30]) or "nothing"),
           "files: " + ", ".join(f"{f['filename']} ({f['size'] / 1e6:.1f} MB)" for f in files[:25]),
           "links: " + ", ".join(f"{k}: {v}" for k, v in (i.get("project_urls") or {}).items())]
    recent = sorted(((f[0].get("upload_time") or "", v) for v, f in (o.get("releases") or {}).items() if f), reverse=True)[:8]
    if recent:
        out.append("recent versions: " + ", ".join(f"{v} ({t[:10]})" for t, v in recent))
    return "\n".join(out + ["", str(i.get("description") or "")])


def _npm(name, version, get):
    o = _json(get(f"https://registry.npmjs.org/{name.replace('/', '%2F')}"))
    if not o:
        return None
    v = version or o["dist-tags"]["latest"]
    p, when = o["versions"][v], o.get("time") or {}
    recent = sorted(((t, k) for k, t in when.items() if k in o["versions"]), reverse=True)[:8]
    out = [f"[npm {name} {v}, released {str(when.get(v))[:10]}] {p.get('description') or ''}",
           "tags: " + ", ".join(f"{k} {x}" for k, x in list(o["dist-tags"].items())[:8]),
           f"licence: {p.get('license')}; engines: {json.dumps(p.get('engines') or {})}; bin: {json.dumps(p.get('bin') or {})}",
           "dependencies: " + (", ".join(f"{k} {x}" for k, x in list((p.get("dependencies") or {}).items())[:40]) or "none"),
           "peer dependencies: " + (", ".join(f"{k} {x}" for k, x in list((p.get("peerDependencies") or {}).items())[:20]) or "none"),
           "recent versions: " + ", ".join(f"{k} ({t[:10]})" for t, k in recent)]
    return "\n".join(out + ["", str(o.get("readme") or "")])


def archived(url):
    """The address of the newest archived copy of a page."""
    return "https://web.archive.org/web/2id_/" + urlunsplit(urlsplit(url)._replace(fragment=""))
