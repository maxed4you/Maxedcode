"""Where a delete lands. AUTO mode runs an ordinary delete without asking, so it must be sure of the place: inside the
project or the temp folder. Anything else (another folder, the project itself, its .git, a path that cannot be read from the
command) is a reason to ask. A guard against a wrong command, not a sandbox: a program started by the command is not seen."""
import ast
import os
import re
import tempfile
from pathlib import Path

DELETERS = {"remove-item", "ri", "rm", "del", "erase", "rmdir", "rd", "unlink", "shred"}
_CD = {"cd", "chdir", "sl", "set-location", "push-location", "pushd"}
_BACK = {"pop-location", "popd"}
_LIST = {"get-childitem", "gci", "dir", "ls", "get-item", "gi", "resolve-path", "find"}
_SHELLS = {"cmd", "powershell", "pwsh", "bash", "sh", "zsh", "wsl", "iex", "invoke-expression", "start-process", "saps", "start"}
_PREFIX = {"sudo", "doas", "command", "builtin", "nohup", "nice", "time", "exec", "env", "try", "if", "else", "elseif", "do", "then",
           "finally", "catch", "call", "foreach-object", "%", "foreach", "for", "while", "where-object", "?", "&", "."}
_TARGET_FLAGS = ("-path", "-literalpath", "-lp", "-pspath")
_VALUE_FLAGS = ("-filter", "-include", "-exclude", "-erroraction", "-ea", "-warningaction", "-wa", "-depth", "-name", "-type",
                "-stream", "-credential", "-informationaction", "-errorvariable", "-ev", "-outvariable", "-ov")
_TOKEN = re.compile(r"\$\{[^}\n]*\}[^\s;|&(){}\"']*|\"(?:`.|[^\"`])*\"?|'(?:''|[^'])*'?|&&|\|\||[;|&\n(){}]|[^\s;|&(){}\"']+")
_DOTNET = re.compile(r"(?i)\[(?:System\.)?IO\.(?:File|Directory)\]::Delete\s*\(\s*([^,)]*)")
_METHOD = re.compile(r"(?i)\.Delete\s*\(|(?:%|\bforeach-object)\s+(?:-m\w*\s+)?[\"']?delete\b")
_NODE = re.compile(r"\b(?:rm|rmdir|unlink)(?:Sync)?\s*\(\s*([^,)]*)")
_REGISTRY = re.compile(r"(?i)^(?:registry::|HK(?:LM|CU|CR|U|CC):|HKEY_)")
_ENV = re.compile(r"(?i)\$\{?env:(\w+(?:\(x86\))?)\}?|%(\w+(?:\(x86\))?)%")
_VAR = re.compile(r"\$\{?(\w+)\}?")
_WORD = r"(\"[^\"\n]*\"|'[^'\n]*'|[^\s;|&(){},\"']+)"
_JOIN = re.compile(r"(?i)(\(\s*)?\bJoin-Path\s+(?:-Path\s+)?" + _WORD + r"\s+(?:-ChildPath\s+)?" + _WORD + r"(?(1)\s*\))")
UNKNOWN = object()


def _home():
    return os.path.expanduser("~")


def _inside(path, root):
    """path is strictly below root."""
    path, root = os.path.normcase(path), os.path.normcase(root).rstrip("\\/")
    return bool(root) and path.startswith(root + os.sep)


def _real(path):
    """The place itself: a link in the way leads out of the project, the last part is the thing deleted."""
    head, tail = os.path.split(os.path.normpath(path))
    try:
        head = os.path.realpath(head)
    except (OSError, ValueError):
        return os.path.normpath(path)
    return os.path.normpath(os.path.join(head, tail))


def safe_target(path, project):
    """A delete of this absolute path stays inside the project (not the whole of it, not its .git) or the temp folder."""
    if not path or path is UNKNOWN or not os.path.isabs(path):
        return False
    path = path.replace("/", os.sep)
    head, tail = os.path.split(path.rstrip("\\/"))
    if re.fullmatch(r"[*?.]+", tail or "") and tail not in (".", ".."):   # "folder\*" empties the folder itself
        path = head
    if any(c in os.path.dirname(path) for c in "*?"):                      # a pattern in the middle: judge what is above it
        path = re.split(r"[*?]", path)[0] + "x"
    path = _real(path)
    if _inside(path, _real(tempfile.gettempdir())):
        return True
    root = _real(project)
    if _inside(_real(_home()) + os.sep + "x", root):                        # started in the home folder or above: no project
        return False
    git = os.path.join(root, ".git")
    return _inside(path, root) and os.path.normcase(path) != os.path.normcase(git) and not _inside(path, git)


def in_a_repo(path):
    """The file lies in a git work tree (not in its .git): a file named one by one there is ordinary work on another project."""
    folder = os.path.dirname(_real(path))
    if ".git" in folder.lower().split(os.sep):
        return False
    home = os.path.normcase(_real(_home()))
    while folder and os.path.normcase(folder) != home and os.path.dirname(folder) != folder:
        if os.path.exists(os.path.join(folder, ".git")):
            return True
        folder = os.path.dirname(folder)
    return False


def _joined(m):
    """Join-Path a b as one quoted word, its variables still in it."""
    a, b = (w.strip("\"'") for w in m.group(2, 3))
    return m.group(0) if m.group(3)[0] == "-" else f'"{a}{os.sep}{b}"'


def _tokens(text):
    return _TOKEN.findall(text)


def _commands(text):
    """(words, piped) of every command: cut at ; | & ( ) { } and line ends outside quotes."""
    words, piped = [], False
    for t in _tokens(text) + [";"]:
        if t in (";", "|", "&", "&&", "||", "\n", "(", ")", "{", "}"):
            if words:
                yield words, piped
            if words or t in ("|", ";", "\n", "&&", "||"):
                piped = t == "|" or (piped and t in "({" and not words)
            words = []
        else:
            words.append(t)


class _Reader:
    """Follows one command line: its folder, its simple variables, what it lists and what it deletes."""

    def __init__(self, cwd, project):
        self.cwd, self.project, self.stack, self.vars = cwd, project, [], {}
        self.listed, self.bad, self.later = [], None, False

    def text(self, word):
        """The value of a word, or UNKNOWN when a part of it is only known at run time."""
        raw = word
        if word[:1] == "'":
            return word.strip("'")
        word = word.strip('"')
        word = _ENV.sub(lambda m: os.environ.get(m.group(1) or m.group(2), "\0"), word)

        def var(m):
            name = m.group(1).lower()
            if name == "home":
                return _home()
            if name == "pwd":
                return self.cwd if self.cwd is not UNKNOWN else "\0"
            v = self.vars.get(name, UNKNOWN)
            return "\0" if v is UNKNOWN else v
        word = _VAR.sub(var, word)
        if "\0" in word or "$" in word or "`" in word or "@" == raw[:1]:
            return UNKNOWN
        return word

    def path(self, word):
        v = self.text(word)
        if v is UNKNOWN:
            return UNKNOWN
        v = re.sub(r"(?i)^(?:microsoft\.powershell\.core\\)?filesystem::", "", v)
        v = re.sub(r"^\\\\[?.]\\(?=[A-Za-z]:)", "", v)                      # \\?\C:\x is C:\x
        if v == "~" or v[:2] in ("~/", "~\\"):
            v = _home() + v[1:]
        if os.name == "nt" and re.fullmatch(r"[A-Za-z]:", v):
            v += "\\"
        if os.path.isabs(v) and (os.name != "nt" or v[1:2] == ":" or v[:2] in ("\\\\", "//")):
            return os.path.normpath(v)
        if os.name == "nt" and (re.match(r"[A-Za-z]:|[\\/]", v) or re.match(r"\w{2,}:", v)):
            return UNKNOWN                                                   # "C:x", "\x", "HKCU:\...": another root
        return UNKNOWN if self.cwd is UNKNOWN else os.path.normpath(os.path.join(self.cwd, v))

    def targets(self, words):
        """Paths among the arguments of a delete or a listing."""
        out, i = [], 0
        while i < len(words):
            w, low = words[i], words[i].lower()
            flag, _, inline = low.partition(":")
            if flag in _TARGET_FLAGS and inline:
                out.append(w.split(":", 1)[1])
            elif low in _VALUE_FLAGS:
                i += 1
            elif not (low.startswith("-") or re.fullmatch(r"/[a-z](?::\S*)?", low) and os.name == "nt" or re.match(r"\d?>|<", low)):
                out += [x for x in (w.split(",") if w[0] not in "\"'" else [w]) if x]
            elif re.fullmatch(r"\d?>>?", low):
                i += 1
            i += 1
        return out

    def flag(self, place):
        self.bad = self.bad or (place if isinstance(place, str) else "a path known only at run time")

    def delete(self, words, piped):
        targets = self.targets(words)
        recursive = any(re.match(r"-r|-[a-z]*r[a-z]*f|-[a-z]*f[a-z]*r|/s", w, re.I) for w in words)
        if not targets:
            if not piped and words is not None:       # `Remove-Item (Get-ChildItem x)`: the target is the command in the brackets
                self.later = True
                return
            targets = ["$_"]
        for t in targets:
            p = self.path(t)
            if _REGISTRY.match(t.strip("\"'")):
                self.flag(t.strip("\"'"))
            elif p is UNKNOWN:
                # "$_.FullName", "$f": what the listing in this command names decides
                places = self.listed or ([self.cwd] if piped else [])
                bad = [x for x in places if x is UNKNOWN or not (safe_target(x, self.project) or self.is_project(x))]
                if bad or not places and (recursive or any(c in t for c in "*?")):
                    self.flag(next((x for x in bad if isinstance(x, str)), None))
            elif not safe_target(p, self.project) and (recursive or re.search(r"[*?]", p) or os.path.isdir(p) or not in_a_repo(p)):
                self.flag(p)

    def is_project(self, path):
        """The project folder itself as the source of a listing: single files picked from it are ordinary work."""
        return (isinstance(path, str) and os.path.normcase(_real(path)) == os.path.normcase(_real(self.project))
                and safe_target(os.path.join(path, "x"), self.project))

    def run(self, text, depth=0):
        for m in _DOTNET.finditer(text):
            if not safe_target(self.path((m.group(1).strip() or "$x")), self.project):
                self.flag(self.path(m.group(1).strip() or "$x"))
        text = _JOIN.sub(_joined, _JOIN.sub(_joined, text))
        for words, piped in _commands(text):
            m = re.fullmatch(r"\$(?:script:|global:|local:)?(\w+)=?(.*)", words[0])
            if m and (words[0].find("=") > 0 or len(words) > 1 and words[1] == "="):
                rest = ([m.group(2)] if m.group(2) else []) + words[1:]
                rest = rest[1:] if rest and rest[0] == "=" else rest
                self.vars[m.group(1).lower()] = self.text(rest[0]) if len(rest) == 1 else UNKNOWN
                words = rest
                if not words:
                    continue
            if len(words) > 2 and words[0][0] == "$" and words[1].lower() == "in":      # foreach ($f in Get-ChildItem x)
                words = words[2:]
            while words and words[0].lower() in _PREFIX:
                words = words[1:]
            if not words:
                continue
            head = os.path.basename(words[0].strip("\"'").replace("\\", "/")).lower()
            head = re.sub(r"\.(?:exe|cmd|bat)$", "", head)
            args = words[1:]
            if head in _CD:
                self.stack.append(self.cwd)
                to = self.targets(args)
                self.cwd = self.path(to[0]) if to else (self.cwd if os.name == "nt" else _home())
            elif head in _BACK:
                self.cwd = self.stack.pop() if self.stack else UNKNOWN
            elif head in DELETERS:
                self.delete(args, piped)
            elif head == "xargs" and any(a.lower() in DELETERS for a in args):
                self.delete([], True)
            elif head in _LIST:
                to = self.targets(args)
                if head == "find" and os.name != "nt":
                    to = to[:1]
                places = [self.path(t) for t in to] or [self.cwd]
                self.listed += places
                if head == "find" and any(a in ("-delete", "-exec", "-execdir") for a in args) and (
                        "-delete" in args or any(a in DELETERS for a in args)):
                    self.delete([], True)
            elif head in ("move-item", "move", "mv", "mi"):              # a whole folder of the home, or a system one, taken away
                p = self.path((self.targets(args) or ["$x"])[0])
                if p is not UNKNOWN and not safe_target(p, self.project) and (
                        os.path.normcase(os.path.dirname(os.path.dirname(p))) == os.path.normcase(os.path.dirname(_home()))
                        or os.path.normcase(os.path.dirname(p)) in (os.path.normcase(os.path.dirname(_home())), os.path.normcase(os.path.splitdrive(p)[0] + os.sep))) and (
                        os.path.isdir(p) or not os.path.splitext(p)[1]):
                    self.flag(p)
            elif re.fullmatch(r"python[\d.]*w?|py", head) and any(a in ("-c", "-C") for a in args[:-1]):
                code = args[[a.lower() for a in args].index("-c") + 1]
                bad = outside_delete_python(code[1:-1] if code[:1] in "\"'" else code, self.project)
                if bad:
                    self.flag(bad)
            elif head in ("node", "bun", "deno") and any(a in ("-e", "--eval", "-p", "eval") for a in args):
                for m in _NODE.finditer(" ".join(args)):
                    word = m.group(1).strip()
                    p = self.path(word) if word[:1] in "'\"" else UNKNOWN
                    if not safe_target(p, self.project):
                        self.flag(p)
            elif head == "robocopy" and any(a.lower() in ("/mir", "/purge") for a in args):
                to = [a for a in args if not a.startswith("/")]
                p = self.path(to[1]) if len(to) > 1 else UNKNOWN
                if not safe_target(p, self.project):
                    self.flag(p)
            elif head in _SHELLS and depth < 3:
                if any(re.fullmatch(r"-e(?:c|nc\w*)?", a, re.I) for a in args) and head in ("powershell", "pwsh"):
                    self.flag(None)                                          # -EncodedCommand hides what it does
                inner = " ".join(self.text(a) if a[0] in "\"'" and self.text(a) is not UNKNOWN else a.strip("\"'") for a in args
                                 if not re.fullmatch(r"/[a-z]|-(?:c|command|noprofile|noninteractive|lc|e)", a, re.I))
                keep = self.cwd, list(self.stack)
                self.run(inner, depth + 1)
                if head not in ("iex", "invoke-expression"):
                    self.cwd, self.stack = keep
        if _METHOD.search(_DOTNET.sub("", text)):                            # Get-ChildItem x | % { $_.Delete() }
            self.delete([], True)
        if self.later:
            self.later = False
            self.delete(["-r"] if re.search(r"(?i)\s-r", text) else [], True)
        return self.bad


def outside_delete(command, project=None, cwd=None):
    """The place outside the project and temp that a shell command deletes from (or a note that it cannot be told), else None."""
    project = project or os.getcwd()
    text = re.sub(r"`\r?\n", " ", command or "").replace("\r", "\n")[:20000]
    return _Reader(cwd or project, project).run(text)


# ---------------------------------------------------------------- Python

_PY_DELETE = {"rmtree", "remove", "unlink", "rmdir", "removedirs"}


def outside_delete_python(code, project=None, commands=None):
    """The same for a py_run snippet: shutil.rmtree, os.remove, Path.unlink. The commands it starts are added to `commands`."""
    project = project or os.getcwd()
    try:
        tree = ast.parse(code or "")
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None
    names, state = {}, {"cwd": project}
    temp = os.path.join(tempfile.gettempdir(), "x")

    def value(n):
        """The path an expression names, or UNKNOWN."""
        if isinstance(n, ast.Constant):
            return n.value if isinstance(n.value, str) else UNKNOWN
        if isinstance(n, ast.Name):
            return names.get(n.id, UNKNOWN)
        if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Div, ast.Add)):
            a, b = value(n.left), value(n.right)
            if a is UNKNOWN:
                return UNKNOWN
            if b is UNKNOWN:                                                  # base / name: judged by its base
                return os.path.join(a, "x") if isinstance(n.op, ast.Div) or a[-1:] in "\\/" else UNKNOWN
            return os.path.join(a, b) if isinstance(n.op, ast.Div) else a + b
        if isinstance(n, ast.JoinedStr):
            parts = [value(v.value) if isinstance(v, ast.FormattedValue) else value(v) for v in n.values]
            return UNKNOWN if UNKNOWN in parts else "".join(parts)
        if isinstance(n, ast.Subscript) and ast.unparse(n.value) == "os.environ":
            k = value(n.slice)
            return UNKNOWN if k is UNKNOWN else os.environ.get(k, UNKNOWN)
        if isinstance(n, ast.Attribute) and n.attr == "parent":
            v = value(n.value)
            return UNKNOWN if v is UNKNOWN else os.path.dirname(absolute(v))
        if isinstance(n, ast.Attribute) and n.attr == "name":
            v = value(n.value)
            return v if v == temp else UNKNOWN
        if isinstance(n, ast.Call):
            f, what = ast.unparse(n.func), n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
            if what in ("home",) and f.endswith("Path.home"):
                return _home()
            if what in ("cwd", "getcwd"):
                return state["cwd"]
            if what in ("mkdtemp", "gettempdir", "TemporaryDirectory", "NamedTemporaryFile", "mktemp"):
                return temp if what != "gettempdir" else tempfile.gettempdir()
            if what in ("getenv", "get") and f in ("os.getenv", "os.environ.get") and n.args:
                k = value(n.args[0])
                return UNKNOWN if k is UNKNOWN else os.environ.get(k, UNKNOWN)
            if what in ("Path", "PurePath", "WindowsPath", "PosixPath", "join", "joinpath", "str", "fspath", "abspath", "realpath",
                        "normpath", "expanduser", "expandvars", "resolve", "absolute"):
                parts = ([n.func.value] if what in ("joinpath", "resolve", "absolute", "expanduser") and isinstance(n.func, ast.Attribute)
                         and f != "os.path.expanduser" else []) + list(n.args)
                vals = [value(p) for p in parts]
                if not vals:
                    return state["cwd"]
                if vals[0] is UNKNOWN:
                    return UNKNOWN
                vals = [("x" if v is UNKNOWN else v) for v in vals]
                out = os.path.join(*vals)
                return os.path.expandvars(os.path.expanduser(out)) if what.startswith("expand") else out
        return UNKNOWN

    def absolute(v):
        return os.path.normpath(os.path.join(state["cwd"], v)) if state["cwd"] is not UNKNOWN or os.path.isabs(v) else UNKNOWN

    bad = []
    for n in sorted((x for x in ast.walk(tree) if hasattr(x, "lineno")), key=lambda x: (x.lineno, x.col_offset)):
        if isinstance(n, ast.Assign):
            for t in n.targets:
                if isinstance(t, ast.Name):
                    names[t.id] = value(n.value)
        elif isinstance(n, ast.For) and isinstance(n.target, ast.Tuple) and isinstance(n.iter, ast.Call) and n.iter.args and (
                ast.unparse(n.iter.func).endswith("walk")) and isinstance(n.target.elts[0], ast.Name):
            names[n.target.elts[0].id] = value(n.iter.args[0])
        elif isinstance(n, (ast.For, ast.comprehension)) and isinstance(n.target, ast.Name) and isinstance(n.iter, ast.Call):
            f = n.iter.func
            if isinstance(f, ast.Attribute) and f.attr in ("glob", "rglob", "iterdir", "scandir", "listdir", "iglob"):
                base = value(n.iter.args[0]) if ast.unparse(f.value) in ("glob", "os") and n.iter.args else value(f.value)
                base = state["cwd"] if base is UNKNOWN and ast.unparse(f.value) == "os" and not n.iter.args else base
                if base is not UNKNOWN and f.attr != "listdir":
                    names[n.target.id] = os.path.join(re.split(r"[*?\[]", base)[0], "x")
        elif isinstance(n, ast.withitem) and isinstance(n.optional_vars, ast.Name):
            names[n.optional_vars.id] = value(n.context_expr)
        elif isinstance(n, ast.With):
            for w in n.items:
                if isinstance(w.optional_vars, ast.Name):
                    names[w.optional_vars.id] = value(w.context_expr)
        elif isinstance(n, ast.Call):
            what = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
            owner = ast.unparse(n.func.value) if isinstance(n.func, ast.Attribute) else ""
            if what == "chdir" and n.args:
                v = value(n.args[0])
                state["cwd"] = UNKNOWN if v is UNKNOWN else absolute(v)
            if n.args and (owner == "subprocess" or f"{owner}.{what}" in ("os.system", "os.popen")):   # a command in the snippet
                a = n.args[0]
                words = [value(x) for x in a.elts] if isinstance(a, (ast.List, ast.Tuple)) else [value(a)]
                if UNKNOWN not in words and state["cwd"] is not UNKNOWN:
                    line = words[0] if len(words) == 1 else " ".join(f"'{w}'" if " " in w and i else w for i, w in enumerate(words))
                    bad += [x for x in [outside_delete(line, project, state["cwd"])] if x]
                    if commands is not None:
                        commands.append(line)
            if what not in _PY_DELETE or what == "remove" and owner not in ("os", ""):
                continue
            of_module = what == "rmtree" or owner in ("os", "shutil") or not owner
            if of_module and not n.args:
                continue
            v = value(n.args[0] if of_module else n.func.value)
            place = UNKNOWN if v is UNKNOWN else absolute(v)
            if place is UNKNOWN:
                if what in ("rmtree", "removedirs"):
                    bad.append("a path known only at run time")
            elif not safe_target(str(place), project) and (what in ("rmtree", "removedirs") or not in_a_repo(str(place))):
                bad.append(str(place))
    return bad[0] if bad else None
