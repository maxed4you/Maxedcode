"""Does a model fit: how much memory it takes with its context, and how much is free. Told before a start, never in its way: an
engine may keep a part in the main memory or read it from the disk, which is slow but works."""
import ctypes
import json
import os
import re
import struct
import subprocess
from contextlib import suppress
from pathlib import Path

NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

GB = 1e9
# bytes of one stored number, by the format of the context cache (llama.cpp: 16 bits unless told otherwise)
WIDTH = {"": 2.0, "f16": 2.0, "bf16": 2.0, "f32": 4.0, "q8_0": 34 / 32, "q5_0": 22 / 32, "q4_0": 18 / 32}
SIZES = {0: "B", 1: "b", 2: "H", 3: "h", 4: "I", 5: "i", 6: "f", 7: "?", 10: "Q", 11: "q", 12: "d"}
SHARD = re.compile(r"-\d{5}-of-(\d{5})\.gguf$", re.I)


def _gguf(path):
    """The settings in a GGUF header, up to the vocabulary."""
    out = {}
    with open(path, "rb") as f:
        def take(fmt):
            return struct.unpack("<" + fmt, f.read(struct.calcsize("<" + fmt)))[0]

        def value(kind):
            if kind == 8:
                return f.read(take("Q")).decode("utf-8", "replace")
            if kind == 9:
                sub, n = take("I"), take("Q")
                return [value(sub) for _ in range(n)]
            return take(SIZES[kind])
        if f.read(4) != b"GGUF":
            return out
        take("I"), take("Q")
        with suppress(struct.error, KeyError, MemoryError):
            for _ in range(take("Q")):
                key = f.read(take("Q")).decode("utf-8", "replace")
                if key.startswith("tokenizer."):
                    break
                out[key.partition(".")[2]] = value(take("I"))
    return out


def _basalt(path):
    """The same settings from the "meta" part of a Basalt file (its layout: launch.basalt_ctx)."""
    with open(path, "rb") as f:
        magic, _version, count = struct.unpack("<8sII", f.read(16))
        f.seek(64)
        for _ in range(min(count, 64) if magic == b"BASALTMF" else 0):
            part = f.read(128)
            if part[:64].split(b"\0")[0] == b"meta":
                offset, size = struct.unpack("<QQ", part[64:80])
                f.seek(offset)
                text = f.read(min(size, 1 << 20)).decode("utf-8", "replace")
                # its start is enough: the vocabulary behind the settings can be longer than what was read
                return {k: json.loads(v) for k, v in re.findall(r'"\w+\.([\w.]+)"\s*:\s*(\d+|\[[\d,\s]*\])', text)}
    return {}


def per_token(meta):
    """Numbers a model stores for one token of context, or None. At most: layers with a window of their own (sliding_window)
    or a shorter index store less."""
    layers, heads, kv = meta.get("block_count"), meta.get("attention.head_count"), meta.get("attention.head_count_kv")
    kv = heads if kv is None else kv
    if not layers or not kv:
        return None
    most = max(heads) if isinstance(heads, list) else heads or 0
    size = (meta.get("embedding_length") or 0) // most if most else 0
    both = (meta.get("attention.key_length") or size) + (meta.get("attention.value_length") or size)
    # a hybrid model keeps a context only in some layers: named one by one, or every n-th
    stored = sum(kv) if isinstance(kv, list) else kv * (layers // max(1, meta.get("full_attention_interval") or 1))
    return stored * both or None


def weights(path):
    """Bytes of a model: all parts of a split one, every .safetensors of a folder."""
    p = Path(path)
    if p.is_dir():
        return sum(x.stat().st_size for x in p.glob("*.safetensors"))
    parts = SHARD.search(p.name)
    if parts:
        return sum(x.stat().st_size for x in p.parent.glob(p.name[:parts.start()].replace("[", "[[]") + f"-*-of-{parts.group(1)}.gguf"))
    return p.stat().st_size


def need(path, ctx, kv=""):
    """{"weights", "context"} in bytes; context None: the file does not say."""
    meta = {}
    with suppress(Exception):
        meta = _gguf(path) if str(path).lower().endswith(".gguf") else _basalt(path) if str(path).lower().endswith(".basalt") else {}
    each = None
    with suppress(TypeError, ValueError):
        each = per_token(meta)
    return {"weights": weights(path), "context": int(each * WIDTH.get(str(kv or "").lower(), 2.0) * ctx) if each and ctx else None}


def graphics():
    """(free, all) bytes of graphics memory of the NVIDIA cards, or None: no other maker tells it without its own tools."""
    with suppress(Exception):
        said = subprocess.run(["nvidia-smi", "--query-gpu=memory.free,memory.total", "--format=csv,noheader,nounits"],
                              capture_output=True, text=True, timeout=4, creationflags=NO_WINDOW).stdout
        rows = [[int(x) for x in line.split(",")] for line in said.strip().splitlines()]
        if rows:
            return sum(r[0] for r in rows) << 20, sum(r[1] for r in rows) << 20
    return None


def memory():
    """(free, all) bytes of main memory, or None. Free: what programs can get, file caches included."""
    with suppress(Exception):
        if os.name == "nt":
            class Status(ctypes.Structure):
                _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + \
                    [(n, ctypes.c_ulonglong) for n in ("all", "free", "page", "page_free", "virtual", "virtual_free", "more")]
            s = Status(length=ctypes.sizeof(Status))
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s)):
                return s.free, s.all
        elif Path("/proc/meminfo").exists():
            rows = dict(re.findall(r"(\w+):\s+(\d+) kB", Path("/proc/meminfo").read_text()))
            return int(rows["MemAvailable"]) << 10, int(rows["MemTotal"]) << 10
    return None


def look(path, ctx, kv="", beside=True):
    """What is told before a start, in GB, or None when the model is no file. beside False: what runs now is closed first, so its
    memory counts as free (all of it: who holds how much is not known). where: "gpu" all of it fits on the graphics card,
    "split" a part stays in the main memory, "disk" more than both, "" not known."""
    if not path or not ctx or not Path(str(path)).exists():
        return None
    n = need(path, ctx, kv)
    total = n["weights"] + (n["context"] or 0)
    card, main = graphics(), memory()
    one = 0 if beside else 1
    where = ""
    if card and main:
        where = "gpu" if total + 0.6 * GB <= card[one] else "split" if total + 2 * GB <= card[one] + main[one] else "disk"
    gb = lambda x: None if x is None else round(x / GB, 1)
    return {"weights": gb(n["weights"]), "context": gb(n["context"]), "graphics": gb(card and card[one]), "memory": gb(main and main[one]),
            "free": bool(beside), "where": where}


def line(f):
    """The same as one line for the terminal."""
    if not f:
        return ""
    have = " + ".join(x for x in (f["graphics"] is not None and f"{f['graphics']} GB graphics memory", f["memory"] is not None and f"{f['memory']} GB main memory") if x)
    said = {"gpu": "fits on the graphics card", "split": "a part stays in the main memory: slower",
            "disk": "more than both: what does not fit is read from the disk, which is slow, or the start fails"}.get(f["where"])
    return f"Needs about {f['weights']} GB" + (f" + up to {f['context']} GB for the context" if f["context"] is not None else "") + \
        (f"; {'free' if f['free'] else 'this PC has'}: {have}" if have else "") + (f" ({said})" if said else "")
