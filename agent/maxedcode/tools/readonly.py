"""Plan mode: is this command or snippet clearly read-only? What is not clear is asked, not refused.

ps_readonly() knows only one plain command (it also decides what may run in parallel); planning needs
pipelines and several statements: `Get-ChildItem -Recurse | Where-Object { $_.Length -gt 1kb } | Select-Object Name`.
Every word in a command position must be a known reader. Text checks only: nothing is started here.
"""
import re

from .. import shelltool

_GIT_READ = {"status", "log", "diff", "show", "blame", "rev-parse", "rev-list", "ls-files", "ls-tree", "ls-remote",
             "cat-file", "describe", "shortlog", "grep", "name-rev", "for-each-ref", "merge-base", "show-ref",
             "count-objects", "check-ignore", "diff-tree", "whatchanged"}
# Subcommands that both list and change: only these forms list.
_GIT_LIST = {
    "branch": r"(?:\s+(?:-[arvl]+|--all|--remotes|--list|--show-current|--verbose|--(?:sort|format)=\S*))*",
    "tag": r"(?:\s+(?:-l|--list|-n\d*|--sort=\S+)(?:\s+[^-\s]\S*)?)*",
    "remote": r"(?:\s+(?:-v|--verbose|(?:show|get-url)\s+\S+))?",
    "stash": r"\s+(?:list|show)\b.*", "worktree": r"\s+list\b.*", "submodule": r"\s+status\b.*",
    "config": r"\s+(?:(?:--global|--local|--system)\s+)?(?:--get\S*|--list|-l)\b.*", "reflog": r"(?:\s+show\b.*)?",
}


def _git_read(args):
    """`git <args>` only reads (quoted strings in args are already replaced by '')."""
    m = re.fullmatch(r"(?s)(?:(?:-C\s+\S+|--no-pager|-P|--(?:git-dir|work-tree)=\S+)\s+)*([\w-]+)(.*)", args.strip())
    if not m:
        return False
    sub, rest = m.group(1), m.group(2).rstrip()
    if re.search(r"\s(?:--out\w*(?:=|\s)|--ext-diff|-O|--open)", rest + " "):    # writes a file / starts a program
        return False
    return sub in _GIT_READ or bool(sub in _GIT_LIST and re.fullmatch(_GIT_LIST[sub], rest, re.S))


# ── PowerShell ──
_PS_READ = re.compile(
    r"(?i)(?:get|test|select|measure|compare|sort|group|where|resolve|split|join|convertto|convertfrom|find)-[a-z]+"
    r"|foreach-object|format-(?:table|list|wide|custom|hex)|out-(?:string|host|null|default)|write-(?:output|host)"
    r"|(?:set|push|pop)-location|convert-path|import-csv"
    r"|ls|dir|gci|cat|type|gc|select|sls|where|foreach|sort|group|measure|ft|fl|fw|fhx|echo|write|pwd|gl|cd|sl|chdir"
    r"|pushd|popd|gcm|gi|gp|gm|gps|ps|gsv|gv|compare|diff|oh|help|man"
    r"|grep|rg|head|tail|wc|findstr|find|tree|whoami|hostname|tasklist|systeminfo"
    r"|if|elseif|else|for|while|do|until|switch|in|return|break|continue|try|catch|finally")
_PS_STATIC = re.compile(r"(?i)read\w*|exists|get\w*|enumerate\w*|combine|join|format|parse|tryparse|isnullor\w*|max|min|round"
                        r"|floor|ceiling|abs|sqrt|pow|match|matches|ismatch|split|replace|escape|unescape|compare|equals|new")
_PS_METHOD = re.compile(r"(?i)tostring|split|trim\w*|replace|substring|startswith|endswith|contains\w*|tolower\w*|toupper\w*"
                        r"|(?:last)?indexof|pad(?:left|right)|get\w*|equals|match(?:es)?|compareto|add(?:days|hours|minutes|seconds)?"
                        r"|read\w*|where|insert|subtract")
_VERSION = r"[\w-]+(?:\.exe)?[ \t]+(?:--version|-version|-[vV]|--help)[ \t]*(?=$|[;|)}\n])"


def _ps_strings(source):
    """Strings out of the command: '...' -> '', "..." -> '' plus the commands of its $(...) parts. None: unclear."""
    if re.search(r"@['\"]\s*\n", source):       # a here-string
        return None

    def one(m):
        text = m.group(0)
        if text[0] == "'" or "$(" not in text:
            return "''"
        inner = re.findall(r"\$\(((?:[^()]|\([^()]*\))*)\)", text)
        return "''" + "".join(f"({x})" for x in inner) if len(inner) == text.count("$(") else "`"
    return re.sub(r"'(?:[^']|'')*'|\"(?:[^\"`]|`.|\"\")*\"", one, source, flags=re.S)


def ps_reads(command):
    """A PowerShell command where every statement and pipeline part only reads."""
    from . import WRITE_PS_WIN
    if not (command or "").strip() or WRITE_PS_WIN.search(command):
        return False
    src = _ps_strings(command)
    if src is None:
        return False
    src = re.sub(r"`\r?\n", " ", src.replace("\r\n", "\n"))
    src = re.sub(r"(?m)(^|\s)#.*$", r"\1", src)
    src = re.sub(r"(?i)[\d*]?>{1,2}\s*(?:\$null\b|nul\b|&1)", " ", src).replace("&&", ";")
    if re.search(r"[`&>\"]", src):          # an escape, a call operator, a redirect, an unclosed string
        return False
    if re.search(r"\.\w+\s*[-+*/]?=(?!=)", src):       # $file.IsReadOnly = $true
        return False
    if any(not _PS_STATIC.fullmatch(x) for x in re.findall(r"::\s*(\w+)\s*\(", src)) \
            or any(not _PS_METHOD.fullmatch(x) for x in re.findall(r"(?<!:)\.(\w+)\s*\(", src)):
        return False
    if re.search(r"(?i)(?:\bforeach(?:-object)?|[|;{(]\s*%)\s+(?![{(]|-(?:process|begin|end)\b)|\s--pre\b", src):
        return False                        # `| % Delete` calls a method by name; rg --pre starts a program
    src = re.sub(r"(^|[;|{(\n])\s*" + _VERSION, r"\1", src)
    for m in re.finditer(r"(?i)(?:^|[;|{(\n]|(?<![=!<>])=(?!=)|\b(?:in|return|else|do|try|finally)\b)[ \t]*", src):
        rest = src[m.end():]
        if not rest or rest[0] in "$'[@-!+0123456789,(){}|;\n%?":
            continue
        word = re.match(r"[^\s;|{}()=,]*", rest).group(0)
        after = rest[len(word):].lstrip(" \t")
        if after.startswith("=") and re.fullmatch(r"\w+", word):      # @{Name = ...}
            continue
        if re.fullmatch(r"(?i)git(?:\.exe)?", word):
            if not _git_read(re.match(r"[^;|{}()\n]*", rest[len(word):]).group(0)):
                return False
        elif not _PS_READ.fullmatch(re.sub(r"(?i)\.exe$", "", word)):
            return False
    return True


# ── bash ──
_SH_READ = set("ls cat head tail grep egrep fgrep rg wc file stat find du df pwd which type whoami id uname echo printf "
               "realpath readlink basename dirname printenv test [ cd true false sort uniq cut tr nl tac tree jq diff cmp "
               "comm column md5sum sha1sum sha256sum shasum cksum ps lsof hostname sw_vers man".split())
_SED_PRINT = r"\bsed\s+-n\s+(['\"]?)[\d,$]+p\1(?=\s|$)"


def sh_reads(command):
    """The same for a bash command line."""
    from . import WRITE_SH
    if not (command or "").strip() or WRITE_SH.search(command):
        return False
    src = re.sub(_SED_PRINT, "cat", command.replace("\\\n", " "))
    if any("$(" in x or "`" in x for x in re.findall(r'"(?:[^"\\]|\\.)*"', re.sub(r"'[^']*'", "''", src))):
        return False
    src = re.sub(r"'[^']*'|\"(?:[^\"\\]|\\.)*\"", "''", src)
    src = re.sub(r"(?:\d|&)?>{1,2}\s*/dev/null\b|\d?>&\d", " ", src)
    if re.search(r"`|\$\(|[<>]\(|<<|>|[(){}]", src) or re.search(r"(?<!&)&(?!&)", src) or re.search(r"\s--pre\b", src):
        return False
    for part in re.split(r"\|\||&&|[|;\n]", src):
        words = part.split()
        if not words or words[0].startswith("#") or re.fullmatch(_VERSION, part.strip()):
            continue
        head, args = words[0], words[1:]
        if head == "xargs":
            rest = [w for w in args if not w.startswith("-")]
            if not rest or rest[0] not in ("grep", "wc", "cat", "ls", "head", "tail", "stat", "file", "basename", "dirname"):
                return False
        elif head == "command":
            if args[:1] != ["-v"]:
                return False
        elif head == "git":
            if not _git_read(" ".join(args)):
                return False
        elif head not in _SH_READ:
            return False
        elif head in ("sort", "tree") and any(re.match(r"-\w*o|--o", w) for w in args):
            return False
        elif head == "uniq" and sum(not w.startswith("-") for w in args) > 1:      # uniq IN OUT
            return False
    return True


def shell_reads(command):
    return sh_reads(command) if shelltool.POSIX else ps_reads(command)


# Python that can reach past the snippet itself; writes and deletes are permissions.dangerous_python.
_PY_REACHES = re.compile(
    r"\bos\.(?:popen|exec\w*|spawn\w*|posix_spawn\w*|startfile|kill|truncate|link|symlink)\b"
    r"|\bfrom\s+os\s+import\s+(?!path\b|listdir\b|walk\b|environ\b|getcwd\b|scandir\b|stat\b|sep\b)"
    r"|(?<![\w.])(?:exec|eval)\s*\(|\b__import__\b|\b(?:importlib|ctypes|winreg|multiprocessing|socket|smtplib|runpy)\b"
    r"|\.(?:post|put|delete|patch|commit|save|savefig|kill|terminate)\s*\(")


def py_reads(code):
    """A py_run snippet that starts no process and shows no way to change anything."""
    from . import WRITE_PY
    return not (WRITE_PY.search(code or "") or _PY_REACHES.search(code or ""))
