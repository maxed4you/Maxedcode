"""Which files a shell command or a Python snippet writes, moves or deletes: the paths it names itself, also through a
simple variable. For the protected-path rule (permissions.protected_write): a guard against an ordinary write, not a sandbox
(a path put together at run time is not seen). Text that is only written into another file (`Add-Content .gitignore ".env"`)
and reads are no targets."""
import ast
import os
import re

_FIRST = {"set-content", "sc", "add-content", "ac", "clear-content", "clc", "out-file"}      # the path, then the text
_ALL = {"remove-item", "ri", "rm", "del", "erase", "rename-item", "ren", "rni", "move-item", "move", "mv", "mi", "new-item", "ni",
        "tee-object", "tee", "touch", "truncate", "unlink", "shred"}
_LAST = {"copy-item", "copy", "cp", "cpi"}                                                   # only where the copy goes
_PATH_FLAGS = {"-path", "-literalpath", "-filepath", "-destination", "-newname", "-name"}
_VALUE_FLAGS = {"-value", "-encoding", "-itemtype", "-type", "-width", "-filter", "-include", "-exclude", "-inputobject", "-variable",
                "-erroraction", "-ea"}
_WORD = r"\"[^\"]*\"|'[^']*'|[^\s;|&<>()]+"
_REDIRECT = re.compile(r"(?<![-=<>])\d?>>?\s*(" + _WORD + ")")
_DOTNET = re.compile(r"(?i)\bFile\]?::(?:WriteAll\w*|AppendAll\w*|AppendText|Create\w*|OpenWrite|Delete|Move|Replace)\s*\(\s*(" + _WORD + ")")
_ASSIGN = re.compile(r"(?m)(?:^|[;{\s])\$?(\w+)\s*=\s*(\"[^\"]*\"|'[^']*')")


def _statements(command):
    """The command cut at ; | & and line ends outside quotes."""
    return [m.group(0) for m in re.finditer(r"(?:\"[^\"]*\"|'[^']*'|[^;|&\n\"'])+", command)]


def shell_targets(command):
    names = {n.lower(): v[1:-1] for n, v in _ASSIGN.findall(command)}

    def text(word):
        word = re.sub(r"(?i)\$\{?env:(\w+)\}?|%(\w+)%", lambda m: os.environ.get(m.group(1) or m.group(2), m.group(0)), word.strip("\"'"))
        m = re.fullmatch(r"\$\{?(\w+)\}?", word)
        return names.get(m.group(1).lower(), word) if m else word
    out = []
    for s in _statements(command):
        bare = re.sub(r"\"[^\"]*\"|'[^']*'", lambda m: m.group(0).replace(">", " "), s)       # a ">" inside a text redirects nothing
        out += [text(m.group(1)) for m in _REDIRECT.finditer(bare)]
        words = re.findall(r"\"[^\"]*\"|'[^']*'|[^\s(){}]+", _REDIRECT.sub(" ", bare))
        while words and words[0].lower() in ("sudo", "try", "if", "else", "do", "then"):
            words.pop(0)
        if not words:
            continue
        head, plain, named, i = words[0].lower(), [], [], 1
        if head == "sed" and any(re.match(r"-\w*i|--in-place", w) for w in words[1:]):
            out += [text(w) for w in words[2:] if not w.startswith("-")]
        if re.fullmatch(r"(?:cmd|powershell|pwsh|bash|sh)(?:\.exe)?", head):           # the command inside the command
            out += [t for w in re.findall(r"\"[^\"]*\"|'[^']*'", s) for t in shell_targets(w[1:-1])]
        elif re.fullmatch(r"(?:python[\d.]*|py)(?:\.exe)?", head) and "-c" in words[1:-1]:
            out += python_targets(words[words.index("-c") + 1].strip("\"") if words[words.index("-c") + 1][0] == '"' else words[words.index("-c") + 1].strip("'"))
        if head not in _FIRST | _ALL | _LAST:
            continue
        while i < len(words):
            w, low = words[i], words[i].lower()
            if low in _PATH_FLAGS and i + 1 < len(words):
                named.append((low, text(words[i + 1])))
                i += 1
            elif low in _VALUE_FLAGS:
                i += 1
            elif not w.startswith("-"):
                plain += [text(x) for x in (w.split(",") if w[0] not in "\"'" else [w]) if x]
            i += 1
        if head in _LAST:
            to = [v for f, v in named if f == "-destination"]
            out += to or plain[-1:] if len(plain) + len(named) > 1 else []
        else:
            out += [v for _, v in named] + (plain if head in _ALL else [] if named else plain[:1])
    return out + [text(m.group(1)) for m in _DOTNET.finditer(command)]


_SELF = {"write_text", "write_bytes", "touch", "unlink"}                 # the object itself is the file
_MODULE = {"remove": 1, "unlink": 1, "truncate": 1, "rename": 2, "replace": 2, "renames": 2, "move": 2, "rmtree": 1}


def python_targets(code):
    try:
        tree = ast.parse(code)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return []
    names, out = {}, []

    def path(n):
        """The end of the path an expression names, or None."""
        if isinstance(n, ast.Constant):
            return n.value if isinstance(n.value, str) else None
        if isinstance(n, ast.Name):
            return names.get(n.id)
        if isinstance(n, ast.BinOp) and isinstance(n.op, (ast.Div, ast.Add)):
            return path(n.right)
        if isinstance(n, ast.JoinedStr) and n.values:
            return path(n.values[-1])
        if isinstance(n, ast.Call):
            f = n.func
            what = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
            if what in ("Path", "PurePath", "WindowsPath", "PosixPath", "join", "joinpath", "with_name", "abspath", "realpath", "str",
                        "fspath", "expanduser") and n.args:
                return path(n.args[-1])
            if what in ("resolve", "absolute", "expanduser") and isinstance(f, ast.Attribute):
                return path(f.value)
        return None

    def writes(mode):
        return isinstance(mode, ast.Constant) and isinstance(mode.value, str) and bool(set(mode.value) & set("wax+"))
    for n in ast.walk(tree):
        if isinstance(n, ast.Assign) and path(n.value):
            names.update({t.id: path(n.value) for t in n.targets if isinstance(t, ast.Name)})
    for n in ast.walk(tree):
        if not isinstance(n, ast.Call):
            continue
        f, args = n.func, n.args
        what = f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", "")
        owner = getattr(f.value, "id", "") if isinstance(f, ast.Attribute) else None
        mode = next((k.value for k in n.keywords if k.arg == "mode"), None)
        if what == "open" and owner in (None, "io", "codecs", "builtins"):
            if args and writes(mode or (args[1] if len(args) > 1 else None)):
                out.append(path(args[0]))
        elif what == "open" and writes(mode or (args[0] if args else None)):
            out.append(path(f.value))
        elif owner in ("os", "shutil") and what in _MODULE:
            out += [path(a) for a in args[:_MODULE[what]]]
        elif owner == "shutil" and what in ("copy", "copy2", "copyfile") and len(args) > 1:
            out.append(path(args[1]))
        elif what in ("set_key", "unset_key") and args:                 # python-dotenv
            out.append(path(args[0]))
        elif isinstance(f, ast.Attribute) and (what in _SELF or what in ("rename", "replace") and len(args) == 1):
            out += [path(f.value), *(path(a) for a in args[:1] if what in ("rename", "replace"))]
    return [x for x in out if x]
