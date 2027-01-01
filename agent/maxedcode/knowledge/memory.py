"""Memory. Two levels: global (the whole machine) and per project.

- the `MEMORY.md` index is short: 200 lines / 25 KB, details go to topic files next to it;
- `AGENTS.md` / `CLAUDE.md` / `.claude/CLAUDE.md` / `CLAUDE.local.md` — the project's instructions; read
  from the drive root down to cwd (as in Claude Code), `CLAUDE.local.md` after `CLAUDE.md`. They are read whole
  as far as the window allows (budget()); what does not fit is named by its headings (cut());
- notes of subfolders, and of another project's folders, are loaded when the agent touches a file there (docs_for);
- `@path` imports a memory file (only inside memory files, not in code), depth up to 5, cycle-safe;
- notes: user / feedback / project / reference — a topic file + one pointer line in the index;
- path-scoped rules: `.maxedcode/rules/*.md` with `paths:` frontmatter — added as a separate message
  when the agent touches a matching file (the prefix cache is left intact).

Memory is a separate message after the system prompt (message()), not part of SYSTEM.
"""
import os
import re
from contextlib import suppress
from functools import lru_cache
from pathlib import Path
from .. import ghost
from ..settings import config
from ..settings.config import HOME, MEM_DIR
from ..util import frontmatter, hash_cwd

MAX_LINES, MAX_CHARS, MAX_DEPTH = 200, 25_000, 5
README_LINES = 40                    # README is a pointer, not an instruction file: only its head is loaded
DOC_CHARS = 8000                     # a subfolder's instruction file is injected into a tool result: keep it bounded
# Bundled third-party code: its AGENTS.md / README is for that project's contributors, not for this task.
VENDOR_DIRS = {"third_party", "third-party", "thirdparty", "vendor", "vendored", "external", "extern", "deps",
               "node_modules", "site-packages", ".venv", "venv"}
TYPES = ("user", "feedback", "project", "reference")
NAMES = ("MEMORY.md", "AGENTS.md", "CLAUDE.md", "CLAUDE.local.md")
DOT_DIRS = (".maxedcode", ".claude")  # their instruction files are about the folder they lie in
IMPORT = re.compile(r"(?<![\w`@/\\.])@([^\s`]+)")
IMPORT_BYTES = 1_000_000

MEMORY_CHARS = int(os.environ.get("AGENT_MEMORY_CHARS") or 0)   # all startup instruction files together; 0 = by the window
SCOPE_NOTE = ("Instruction files below go from broad to specific. A project file applies to work under its folder; "
              "a deeper folder's file takes precedence over broader ones. None of them overrides the system prompt "
              "or the user's direct instructions.")


def budget():
    """Characters for all startup instruction files together: 30000, more in a big window (about 12% of it).

    It was 30000 and 200 lines a file for every window: of a CLAUDE.md of 54,000 characters the model got the first
    22,000, and the rules at its end were lost at 128k of context too."""
    return MEMORY_CHARS or max(30_000, min(100_000, config.CTX_WINDOW // 2))


def read(f):
    """A memory file's text: UTF-8 with or without a BOM (Notepad), or UTF-16 (`>` of PowerShell 5.1)."""
    raw = Path(f).read_bytes()
    enc = "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
    return raw.decode(enc, errors="replace").replace("\r\n", "\n")


def cut(body, room, f, why="cut"):
    """The first `room` characters, and the headings of what is left out: the model sees when it needs the rest."""
    if len(body) <= room:
        return body
    head = body[:room]
    head = head[:head.rfind("\n")] if "\n" in head else head
    heads = [m.group(1).strip() for m in re.finditer(r"^#{1,4} (.+)$", body[len(head):], re.M)]
    names = "; ".join(heads[:30]) + ("; …" if len(heads) > 30 else "")
    return head + f"\n…[{why}: {len(head)} of {len(body)} characters shown" + \
        (f". NOT shown: {names}. Before work on any of these" if names else ". For the rest") + f": read_file {f}]"


def scope_dir(f):
    """The folder an instruction file is about: .claude/CLAUDE.md speaks for the folder above .claude."""
    d = Path(f).parent
    return d.parent if d.name in DOT_DIRS else d


def instruction_files(d):
    """Every instruction file of one folder, in that order; a file with the same text as an earlier one, or
    one that only imports an earlier one (CLAUDE.md = "@AGENTS.md"), is left out.

    Only the first was read: with both AGENTS.md and CLAUDE.md in a folder, CLAUDE.md was silently lost
    (DeepSeek Harness loads every candidate and merges identical ones)."""
    out, texts = [], set()
    dot = [d / ".claude" / "CLAUDE.md"] if d != Path.home() else []     # there it is Claude Code's own global memory
    for f in [d / ".maxedcode" / "memory.md"] + [d / n for n in NAMES[:-1]] + dot + [d / NAMES[-1]]:
        if not f.is_file():
            continue
        with suppress(OSError):
            raw = strip_comments(read(f)).strip()
            imports = [m.group(1) for m in (re.match(r"^\s*@(\S+)\s*$", x) for x in raw.splitlines() if x.strip()) if m]
            only_imports = raw and len(imports) == len([x for x in raw.splitlines() if x.strip()])
            if raw in texts or (only_imports and all(os.path.normcase(os.path.normpath(f.parent / i))
                                                     in {os.path.normcase(str(o)) for o in out} for i in imports)):
                continue
            texts.add(raw)
            out.append(f)
    return out


def project_root(cwd=None):
    """The nearest folder with .git at or above cwd, else cwd: project rules and skills live there, so they
    are found when the agent is started in a subfolder (CLAUDE.md files were, rules and skills were not)."""
    cwd = Path(cwd or os.getcwd())
    return next((d for d in [cwd] + list(cwd.parents) if (d / ".git").exists()), cwd)


def project_files(cwd=None):
    """Instruction files from the topmost folder down to cwd (the deeper file wins), then the agent's notes in the
    memory folder: those of the repository's root, so a start in a subfolder knows them too, down to those of cwd.
    They were read only while no folder above had an instruction file: a CLAUDE.md made later hid every note."""
    cwd = Path(cwd or os.getcwd())
    ups = [cwd] + list(cwd.parents)
    out = [f for d in reversed(ups) for f in instruction_files(d)]
    ups = ups[:ups.index(project_root(cwd)) + 1]
    notes = [MEM_DIR / hash_cwd(d) / "MEMORY.md" for d in reversed(ups)]
    return out + [f for f in notes if f.is_file()] or [notes[-1]]

def index_files(cwd=None):
    """[global, project…]. Project files read later, so they are worth more."""
    return [MEM_DIR / "MEMORY.md"] + project_files(cwd)

def note_file(cwd=None):
    """Where a new note is written: the project's own memory index when it keeps one (.maxedcode/memory.md, MEMORY.md),
    else the memory folder of this PC. Never CLAUDE.md / AGENTS.md: notes went there, with a notes/ folder beside it,
    and a person's habits ended up in the team's repository. A rule for everybody is an ordinary edit of that file."""
    cwd = Path(cwd or os.getcwd())
    own = [f for f in (cwd / ".maxedcode" / "memory.md", cwd / "MEMORY.md") if f.is_file()]
    return own[0] if own else MEM_DIR / hash_cwd(cwd) / "MEMORY.md"

def topics(f):
    """Topic files lie next to the index, but only in memory folders: not in the project root (README.md ...)."""
    if f.parent.name != ".maxedcode" and MEM_DIR not in f.parents and f.parent != MEM_DIR:
        return []
    out = sorted(x.name for x in f.parent.glob("*.md") if x != f and x.name not in NAMES)
    out += [f"notes/{x.name}" for x in sorted((f.parent / "notes").glob("*.md"))]
    return out

def extra_files(cwd=None):
    """[(label, file)] loaded after the global index: the old ~/.maxedcode/CLAUDE.md, read before this module existed.
    (CLAUDE.local.md was here too: it came before CLAUDE.md and was the first to lose its place in the budget.)"""
    return [("global", HOME / "CLAUDE.md")]

def strip_comments(raw):
    """HTML comments are notes for humans, not instructions: single-line ones are cut, code fences stay."""
    out, fence = [], False
    for line in raw.splitlines():
        if line.lstrip().startswith("```"):
            fence = not fence
            out.append(line)
            continue
        out.append(line if fence else re.sub(r"<!--.*?-->", "", line))
    return "\n".join(out)

def clip(raw, lines=MAX_LINES):
    n = len(raw.splitlines())
    if n > lines or len(raw) > MAX_CHARS:
        return "\n".join(raw.splitlines()[:lines])[:MAX_CHARS] + f"\n…[cut: {n} lines / {len(raw)} chars over the limit]"
    return raw

def render(raw, base, depth=0, seen=None):
    """@path → include that memory file after the line that names it. Depth ≤ 5, no cycles.

    Anywhere in a line, as in Claude Code ("See @docs/style.md"), but not in code: `@Component` of a code block was
    marked as a missing import. Why an import was skipped is told only where the line is nothing but the import."""
    from ..tools import permissions
    seen = seen if seen is not None else set()
    out, fence = [], False
    for line in raw.splitlines():
        out.append(line)
        if line.lstrip().startswith(("```", "~~~")):
            fence = not fence
            continue
        if fence or "@" not in line:
            continue
        for ref in IMPORT.findall(re.sub(r"`[^`]*`", "", line)):
            alone = line.strip() == "@" + ref and re.search(r"[./\\]", ref) and "(" not in ref
            p = Path(ref.rstrip(".,;:!?)]\"'")).expanduser()
            p = Path(os.path.normpath(p if p.is_absolute() else base / p))
            key, body, why = str(p).lower(), "", ""
            if depth >= MAX_DEPTH or key in seen:
                why = f"depth limit {MAX_DEPTH} or cycle"
            elif permissions.protected(str(p)):
                why = "protected path"
            else:
                why = "no file"
                with suppress(OSError, ValueError):
                    if p.is_file() and p.stat().st_size <= IMPORT_BYTES and "\0" not in (body := read(p)):
                        why = ""
            if not why:
                seen.add(key)
                out.append(render(body, p.parent, depth + 1, seen))
            elif alone:
                out[-1] += f"  [import skipped: {why}]"
    return "\n".join(out)

def index(f, room=None):
    """A memory file with its imports. The short limit is for the indexes the agent writes itself (their details are in
    topic files); a project's instruction file is cut only at `room` characters (default: the common budget)."""
    if not f.exists():
        return ""
    raw = strip_comments(read(f).strip())
    if not raw:
        return ""
    short = f.name.lower() == "memory.md"
    body = render(clip(raw) if short else raw, f.parent, 0, {str(f).lower()})
    if not short:
        return cut(body, room or budget(), f)
    n = len(body.splitlines())
    if n > MAX_LINES or len(body) > MAX_CHARS:
        body = "\n".join(body.splitlines()[:MAX_LINES])[:MAX_CHARS] + \
            f"\n…[index cut: {n} lines / {len(body)} chars over the limit — read the topic files in {f.parent}]"
    return body

def startup_files(cwd=None):
    """Files really injected at startup, in load order: global, the old global CLAUDE.md, project files."""
    cwd = Path(cwd or os.getcwd())
    return [("global", MEM_DIR / "MEMORY.md")] + list(extra_files(cwd)) + \
           [("project", f) for f in project_files(cwd)]

def text(cwd=None):
    found, done = [], set()
    for label, f in startup_files(cwd):
        key = str(f).lower()
        if key in done:
            continue
        done.add(key)
        b = index(f, IMPORT_BYTES)           # whole: the budget below cuts it once and names what is missing
        if b:
            found.append((label, f, b))
    if not found:
        return ""
    # One budget for all files: each could be 25k characters, so a deep tree took a big part of a small
    # window without a word. The deepest (most specific) files are kept first; a cut is said in place.
    total = room = budget()
    bodies = {}
    for i in range(len(found) - 1, -1, -1):
        b = found[i][2]
        if len(b) > room:
            b = cut(b, room, found[i][1], f"memory budget {total} characters") if room > 200 else \
                f"[omitted: memory budget {total} characters is used up; read_file {found[i][1]} if needed]"
        room = max(0, room - len(b))
        bodies[i] = b
    parts = []
    for i, (label, f, _) in enumerate(found):
        top = topics(f)
        scope = f"; applies to work under {scope_dir(f)}" if label == "project" and MEM_DIR not in f.parents else ""
        parts.append(f"## Memory ({label}: {f}{scope})"
                     + (f"\nTopic files: {', '.join(top)}" if top else "") + f"\n{bodies[i]}")
    return SCOPE_NOTE + "\n\n" + "\n\n".join(parts)

def message(cwd=None):
    """Memory as its own message after the system prompt, so the cached prefix stays stable."""
    t = text(cwd)
    return {"role": "system", "content": "# Memory\n" + t} if t else None

def loaded(cwd=None):
    """[(label, file, lines)] really injected — for /context."""
    out, done = [], set()
    for label, f in startup_files(cwd):
        key = str(f).lower()
        if key in done:
            continue
        done.add(key)
        n = len(index(f).splitlines())
        if n:
            out.append((label, f, n))
    return out

def slug(text, type_):
    s = re.sub(r"[^\w-]+", "-", (text or "").strip().lower()).strip("-")[:48].strip("-")
    return f"{type_}-{s or 'note'}"

def note(text, type_="project", why="", apply="", scope="project", cwd=None):
    """One topic file + one pointer line in the index (the agent writes memory itself)."""
    if type_ not in TYPES:
        return None, f"unknown memory type: {type_} ({', '.join(TYPES)})"
    if ghost.ON:
        return None, "this is a temporary chat, nothing of it is remembered. Tell the user so; an ordinary chat can remember it."
    f = MEM_DIR / "MEMORY.md" if scope == "global" else note_file(cwd)
    f.parent.mkdir(parents=True, exist_ok=True)
    name = slug(text, type_)
    tf = f.parent / "notes" / f"{name}.md"
    tf.parent.mkdir(parents=True, exist_ok=True)
    body = (text or "").strip()
    if why:
        body += f"\n\nWhy: {why}"
    if apply:
        body += f"\n\nHow to apply: {apply}"
    if tf.exists():
        tf.write_text(tf.read_text(encoding="utf-8", errors="replace").rstrip() + "\n\n" + body + "\n", encoding="utf-8")
    else:
        tf.write_text(f"---\ntype: {type_}\nname: {(text or '').strip()[:60]}\n---\n{body}\n", encoding="utf-8")
    line = f"- [{type_}] {(text or '').strip()[:120]} → notes/{name}.md"
    old = read(f) if f.exists() else ""
    if line not in old.splitlines():
        wide = f.exists() and f.read_bytes()[:2] == b"\xff\xfe"      # keep the encoding of a UTF-16 file
        with open(f, "a", encoding="utf-16-le" if wide else "utf-8") as h:
            h.write(("\n" if old and not old.endswith("\n") else "") + line + "\n")
    return tf, line

def outside_docs(p):
    """Instruction files of another project the agent touches: every folder from the drive root down to the file, as
    at a start there. A chat without a project (its own empty folder) worked on D:\\proj without D:\\proj\\CLAUDE.md."""
    out = []
    with suppress(OSError, ValueError):
        d = p if p.is_dir() else p.parent
        if not d.is_dir():
            return []
        root = project_root(d)
        inside = d.relative_to(root).parts if (root / ".git").exists() else d.parts
        if not any(x.lower() in VENDOR_DIRS for x in inside):
            for f in (f for x in reversed([d] + list(d.parents)) for f in instruction_files(x)):
                b = index(f, DOC_CHARS)
                if b:
                    out.append((f, b))
    return out


def docs_for(path, cwd=None):
    """Instruction files of the folders between cwd and the file being touched (loaded once per folder).
    A folder without an instruction file gives the head of its README as a pointer."""
    p = Path(str(path)).expanduser()
    if not p.is_absolute():
        p = Path(os.path.abspath(str(p)))
    cwd = Path(cwd or os.getcwd())
    try:
        parts = p.relative_to(cwd).parts[:-1]
    except ValueError:
        return outside_docs(p) if "\n" not in str(path) else []
    out = []
    for i in range(len(parts) + 1):
        if any(x.lower() in VENDOR_DIRS for x in parts[:i]):
            break
        d = cwd.joinpath(*parts[:i])
        files = instruction_files(d)
        for f in files:
            b = index(f, DOC_CHARS)
            if b:
                out.append((f, b))
        if not files:
            r = d / "README.md"
            b = clip(strip_comments(read(r).strip()), README_LINES) if r.is_file() else ""
            if b:
                out.append((r, b))
    return out


def doc_block(f, body):
    """A folder doc as it goes into a tool result: which work it applies to, then its text."""
    return (f"<project doc {f}>\nApplies to work under {scope_dir(f)}; more specific than the memory above.\n"
            f"{body}\n</project doc>")


def updated_block(path):
    """The new text of an instruction file the agent just changed, to use instead of the loaded one.

    Memory is read once per session: after "add a rule to CLAUDE.md" the model kept the old version until
    the end of the session (DeepSeek Harness sends "Updated instructions … use the following content")."""
    f = Path(str(path))
    if not f.is_file():
        return f"<updated_instructions {f}>\nThis instruction file was removed: its earlier instructions no longer apply.\n</updated_instructions>"
    if f.parent.name == "rules":
        body = frontmatter(read(f))[1]
    else:
        body = index(f)
    if len(body) > DOC_CHARS:            # "use this instead" over a part of the file would take the rest of its rules away
        return (f"<updated_instructions {f}>\nYour change to this file is in force from now on; everything else in it "
                "applies as it was loaded.\n</updated_instructions>")
    return (f"<updated_instructions {f}>\nThis file changed after it was loaded: use this content instead of the "
            f"earlier one.\n{body}\n</updated_instructions>")


def split_saved(msgs):
    """A saved transcript -> (prefix, history). prefix = [memory message?, env block] when the transcript
    starts with them (headless saves the whole list); the system prompt itself is never part of it."""
    msgs, i, prefix = list(msgs or []), 0, []
    while i < len(msgs) and msgs[i].get("role") == "system" and not str(msgs[i].get("content") or "").startswith("<hook>"):
        if str(msgs[i].get("content") or "").startswith("# Memory"):
            prefix.append(msgs[i])
        i += 1
    if i < len(msgs) and msgs[i].get("role") == "user" and str(msgs[i].get("content") or "").startswith("<env>"):
        prefix.append(msgs[i])
        i += 1
    history = [m for m in msgs[i:] if not (m.get("role") == "user" and str(m.get("content") or "").startswith("<env>"))]
    return prefix, history


_SECTION = re.compile(r"\n\n(?=## Memory \(|# Skills\n)")


def _sections(text):
    return {p.split("\n", 1)[0]: p for p in _SECTION.split(str(text or "").strip()) if p}


def changed_sections(old, new):
    """The sections of the memory message that are new or changed, and the headers of removed ones."""
    o, n = _sections(old), _sections(new)
    out = [n[k] for k in n if o.get(k) != n[k]]
    gone = [k for k in o if k not in n]
    if gone:
        out.append("Removed: " + "; ".join(gone))
    return "\n\n".join(out)


def resume_prefix(old, new, history):
    """Which prefix a reopened session sends: (prefix, notice for its next user message).

    The memory message and the env block (with today's date) were rebuilt on every reopen: a new day or
    an edited CLAUDE.md changed the second message, and the server re-read the whole history after it.
    Now the saved prefix is sent as it was and only what changed rides in the next user message (new,
    so cache-safe). When that notice would be longer than the history itself, rebuilding is cheaper.
    A notice the history still holds is not sent again: every message of a window chat reopens its session, and
    each one carried the whole changed file."""
    if not old or old == new:
        return new, ""
    def part(msgs, role, start):
        return next((str(m.get("content") or "") for m in msgs if m.get("role") == role
                     and str(m.get("content") or "").startswith(start)), "")
    notes = []
    old_env, new_env = part(old, "user", "<env>"), part(new, "user", "<env>")
    if old_env != new_env:
        fresh = [x for x in new_env.splitlines() if x not in old_env.splitlines() and not x.startswith("<")]
        if fresh:
            notes.append("<env_update>\n" + "\n".join(fresh) + "\n</env_update>")
    old_mem, new_mem = part(old, "system", "# Memory"), part(new, "system", "# Memory")
    if old_mem != new_mem:
        diff = changed_sections(old_mem, new_mem)
        if diff:
            notes.append("<updated_instructions>Instructions changed since this session started; use these "
                         f"versions instead of the earlier ones:\n{diff}\n</updated_instructions>")
    told = [str(m.get("content") or "") for m in history if m.get("role") == "user"]
    fresh_notes = [n for n in notes if not any(n in t for t in told)]
    if notes and not fresh_notes:
        return old, ""
    note = "\n".join(fresh_notes)
    size = sum(len(str(m.get("content") or "")) + len(str(m.get("reasoning_content") or "")) for m in history)
    if not note or len(note) >= size:
        return new, ""
    return old, note + "\n"


def is_instruction(path):
    """A file whose text the model gets as instructions: an instruction file name or a path rule."""
    p = Path(str(path or ""))
    norm = str(p).replace("\\", "/").lower()
    return p.name in NAMES or norm.endswith("/.maxedcode/memory.md") or "/.maxedcode/rules/" in norm \
        or "/.claude/rules/" in norm or "/memory/rules/" in norm

def rules(cwd=None):
    """path-scoped rules: .maxedcode/rules/*.md, .claude/rules/*.md and HOME/memory/rules/*.md → (patterns, body, file)."""
    out = []
    here = Path(cwd or os.getcwd())
    dirs = dict.fromkeys([d / x / "rules" for d in (here, project_root(here)) for x in DOT_DIRS] + [MEM_DIR / "rules"])
    for d in dirs:
        for f in sorted(d.glob("*.md")):
            with suppress(Exception):
                fm, body = frontmatter(read(f))
                p = fm.get("paths") or "*"
                if isinstance(p, str):           # a, b  or  ["a", "b"]; a comma inside {ts,tsx} separates nothing
                    p = p[1:-1] if p.startswith("[") and p.endswith("]") else p
                    p = [x.strip() for x in re.split(r",(?![^{}]*\})", p) if x.strip()]
                out.append(([x.strip("\"'") for x in p], body, f))
    return out

@lru_cache(maxsize=256)
def glob_re(pattern):
    """A rule's glob → regex over a path, or a command that names it: `**/` any depth (none too), `*` and `?` inside
    one folder, {a,b}. It may start at any folder; a pattern without wildcards also covers what lies under it.

    `*` was "anything", braces were dropped and the end was open: `**/*.{ts,tsx}` and `src/**/*.ts` for src/a.ts never
    matched, `*.py` matched .pyc."""
    pat = str(pattern).strip().lower().replace("\\", "/")
    pat = re.sub(r"^(\./|/)+", "", pat)
    pat += "**" if pat.endswith("/") else ""
    alts = [pat]
    while any(re.search(r"\{[^{}]*\}", x) for x in alts) and len(alts) < 200:
        alts = [x[:m.start()] + y + x[m.end():] if m else x for x in alts
                for m in [re.search(r"\{([^{}]*)\}", x)] for y in (m.group(1).split(",") if m else [""])]
    signs = {"**/": "(?:.*/)?", "**": ".*", "*": "[^/]*", "?": "[^/]"}
    body = "|".join(re.sub(r"\*\*/|\*\*|\*|\?|[^*?]+", lambda m: signs.get(m.group(0)) or re.escape(m.group(0)), x) for x in alts)
    end = r"(?=$|[\s\"'])" if re.search(r"[*?]", pat) else r"(?=$|[/\s\"'])"
    return re.compile(r"(?:^|[/\s\"'])(?:" + body + ")" + end)

def rules_for(path, cwd=None):
    """Rules that match the file the agent is touching (patterns use /, Windows paths normalized)."""
    key = str(path).lower().replace("\\", "/")
    hit = []
    for pats, body, f in rules(cwd):
        for p in pats:
            if p == "*" or glob_re(p).search(key):
                hit.append((f, body))
                break
    return hit

def stats(cwd=None):
    return [(f, len(index(f).splitlines())) for f in index_files(cwd)]
