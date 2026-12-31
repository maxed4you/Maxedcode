"""Run a model on this PC (maxedcode/models/launch.py): contexts offered, the remembered choice, GGUF files found and
read, a busy port never freed by killing an unknown program, and the LM Studio start (one slot, nothing
reloaded when it already serves the choice). No server is started: commands are faked."""
import json
import os
import sys
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

_HOME = tempfile.TemporaryDirectory(prefix="maxedcode-launch-tests-")
os.environ.setdefault("AGENT_HOME", _HOME.name)

from maxedcode.models import launch, servers  # noqa: E402
from maxedcode.settings import configs  # noqa: E402

# config may be imported already with another home (several suites in one process): never the real one
launch.home = lambda: Path(_HOME.name)
launch.state_file = lambda: Path(_HOME.name) / "launch.json"      # configs/launch.json of this suite alone
launch.models_file = lambda: Path(_HOME.name) / "models.json"


def gguf(path, ctx, arch="llama", extra_array=True):
    """A minimal GGUF header: general.architecture, an array before the context (as tokenizers have), ctx."""
    def s(text):
        b = text.encode()
        return struct.pack("<Q", len(b)) + b
    kv = [s("general.architecture") + struct.pack("<I", 8) + s(arch)]
    if extra_array:
        kv.append(s("general.tags") + struct.pack("<I", 9) + struct.pack("<IQ", 8, 2) + s("a") + s("bc"))
    kv.append(s(f"{arch}.context_length") + struct.pack("<I", 4) + struct.pack("<I", ctx))
    Path(path).write_bytes(b"GGUF" + struct.pack("<IQQ", 3, 0, len(kv)) + b"".join(kv))


class Contexts(unittest.TestCase):
    def test_steps_stop_at_what_the_model_takes_and_keep_its_own(self):
        self.assertEqual(launch.ctx_options(131072), [16384, 32768, 65536, 131072])
        self.assertEqual(launch.ctx_options(None, 98304), [16384, 32768, 65536, 98304, 131072, 262144])
        self.assertEqual(launch.ctx_options(8192), [16384])          # never below what the agent needs

    def test_a_model_of_a_million_is_offered_all_of_it_an_unknown_one_up_to_256k(self):
        self.assertEqual(launch.ctx_options(1048576)[-3:], [262144, 524288, 1048576])
        self.assertEqual(launch.ctx_options(None)[-1], 262144)

    def test_the_last_context_used_with_a_model_wins(self):
        st = {"ctx": {"lmstudio|m": 65536}}
        self.assertEqual(launch.default_ctx("lmstudio", {"id": "m", "max_ctx": 131072}, st), 65536)
        self.assertEqual(launch.default_ctx("lmstudio", {"id": "x", "max_ctx": 131072}, st), 32768)
        self.assertEqual(launch.default_ctx("llamacpp", {"id": "s", "ctx": 98304}, st), 98304)
        self.assertEqual(launch.default_ctx("ollama", {"id": "y", "max_ctx": 20000}, st), 20000)

    def test_remember_keeps_choices_per_server(self):
        launch.remember("lmstudio", model="a", ctx=32768)
        launch.remember("llamacpp", script=str(Path(_HOME.name) / "start.bat"))
        st = launch.load_state()
        self.assertEqual(st["kind"], "llamacpp")
        self.assertEqual(st["model"]["lmstudio"], "a")
        self.assertEqual(st["ctx"]["lmstudio|a"], 32768)
        own = launch.own_ways(st)
        self.assertEqual(own[0]["command"], str(Path(_HOME.name) / "start.bat"))   # a picked script: an own way
        self.assertEqual(st["way"]["llamacpp"], own[0]["id"])


class Gguf(unittest.TestCase):
    def test_context_is_read_from_the_header_past_arrays(self):
        with tempfile.TemporaryDirectory() as d:
            gguf(Path(d, "m.gguf"), 131072, "qwen3")
            self.assertEqual(launch.gguf_ctx(Path(d, "m.gguf")), 131072)
            Path(d, "bad.gguf").write_bytes(b"nope")
            self.assertIsNone(launch.gguf_ctx(Path(d, "bad.gguf")))

    def test_projectors_and_later_parts_are_not_models(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("big-00001-of-00002.gguf", "big-00002-of-00002.gguf", "mmproj-big.gguf", "tiny.gguf"):
                gguf(Path(d, name), 4096)
            with open(Path(d, "solo.gguf"), "wb") as f:
                f.truncate(60_000_000)
            with patch.object(launch, "gguf_dirs", lambda: [Path(d)]):
                names = sorted(p.name for p, _ in launch.gguf_files())
            # tiny.gguf is too small to be a model; the split model counts once
            self.assertEqual(names, ["big-00001-of-00002.gguf", "solo.gguf"])


    def test_a_folder_of_ones_own_counts_once_without_draft_heads_with_the_size_of_all_parts(self):
        # C:\LocalModels\models and its folders, as the search of the disks found them (2026-12-27): every model
        # twice, an MTP head as a model, and a split model as big as its first part (its header only)
        with tempfile.TemporaryDirectory() as d:
            inner = Path(d, "Qwen-125B")
            inner.mkdir()
            for name, size in (("q-00001-of-00002.gguf", 1000), ("q-00002-of-00002.gguf", 70_000_000),
                               ("mtp-q-Q8_0.gguf", 60_000_000), ("mmproj-F16.gguf", 60_000_000)):
                with open(inner / name, "wb") as f:
                    f.truncate(size)
            with patch.object(launch, "load_state", lambda: {"model_dirs": [d, str(inner)]}), \
                    patch.object(Path, "home", lambda: Path(d, "nobody")):
                found = launch.gguf_files()
            self.assertEqual([(p.name, size) for p, size in found], [("q-00001-of-00002.gguf", 70_001_000)])


def basalt(path, meta):
    """A Basalt model file: "BASALTMF", version 2, its parts' table from byte 64 (name, offset, size), the parts."""
    import json
    body = json.dumps(meta).encode()
    parts = [(b"tokenizer/vocab.json", b"{}"), (b"meta", body)]
    table, data, offset = b"", b"", 64 + 128 * len(parts)
    for name, content in parts:
        table += name.ljust(64, b"\0") + struct.pack("<QQ", offset + len(data), len(content)) + bytes(48)
        data += content
    Path(path).write_bytes(b"BASALTMF" + struct.pack("<IIQ", 2, len(parts), 0).ljust(56, b"\0") + table + data)


class BasaltFiles(unittest.TestCase):
    def test_the_context_comes_from_its_meta_part(self):
        with tempfile.TemporaryDirectory() as d:
            basalt(Path(d, "m.basalt"), {"format": "basalt", "gguf_kv": {"general.name": "M", "mistral5.context_length": 1048576}})
            self.assertEqual(launch.model_ctx(Path(d, "m.basalt")), 1048576)
            basalt(Path(d, "none.basalt"), {"format": "basalt", "gguf_kv": {}})
            self.assertIsNone(launch.model_ctx(Path(d, "none.basalt")))
            Path(d, "bad.basalt").write_bytes(b"nope")
            self.assertIsNone(launch.model_ctx(Path(d, "bad.basalt")))
            gguf(Path(d, "m.gguf"), 131072)
            self.assertEqual(launch.model_ctx(Path(d, "m.gguf")), 131072)
            self.assertIsNone(launch.model_ctx(Path(d, "m.safetensors")))


class OllamaOff(unittest.TestCase):
    """Ollama is off: its models come from its manifests; since Ollama 0.13 in manifests-v2 (manifests stays empty),
    and OLLAMA_MODELS may put them anywhere (C:\LocalModels\ollama\models here)."""

    def test_the_models_of_both_folders_with_their_sizes(self):
        import json
        with tempfile.TemporaryDirectory() as d:
            new = Path(d, "manifests-v2", "ollama.com", "library", "qwen4")
            new.mkdir(parents=True)
            (new / "35b-a3b").write_text(json.dumps({"layers": [
                {"mediaType": "application/vnd.ollama.image.model", "size": 30_000_000_000},
                {"mediaType": "application/vnd.ollama.image.model", "size": 22_000_000_000},
                {"mediaType": "application/vnd.ollama.image.template", "size": 900}]}), encoding="utf-8")
            old = Path(d, "manifests", "registry.ollama.ai", "someone", "tiny")
            old.mkdir(parents=True)
            (old / "latest").write_text("{}", encoding="utf-8")
            with patch.object(launch, "ollama_dir", lambda: Path(d)), patch.object(servers, "port_down", lambda base: True), \
                    patch.object(launch, "gguf_dirs", lambda: []):          # not the models of the PC the test runs on
                models = launch.ollama_models()
        self.assertEqual([(m["id"], m["size"]) for m in models], [("qwen4:35b-a3b", 52_000_000_000), ("someone/tiny:latest", None)])

    def test_the_context_comes_from_the_model_layer_file(self):
        import json
        with tempfile.TemporaryDirectory() as d:
            tag = Path(d, "manifests-v2", "ollama.com", "library", "qwen4")
            tag.mkdir(parents=True)
            (tag / "35b").write_text(json.dumps({"layers": [
                {"mediaType": "application/vnd.ollama.image.model", "digest": "sha256:abc", "size": 9}]}), encoding="utf-8")
            Path(d, "blobs").mkdir()
            gguf(Path(d, "blobs", "sha256-abc"), 1048576, "qwen4")
            with patch.object(launch, "ollama_dir", lambda: Path(d)), patch.object(servers, "port_down", lambda base: True):
                self.assertEqual(launch.ollama_models()[0]["max_ctx"], 1048576)


class Port(unittest.TestCase):
    def test_an_unknown_program_on_the_port_is_never_killed(self):
        said = []
        with patch.object(servers, "port_down", lambda *a, **k: False), \
                patch.object(servers, "kind_of", lambda *a, **k: ""), \
                patch.object(launch, "listener", lambda port: 4242), \
                patch.object(launch, "kill") as kill, patch.object(launch, "stop") as stop:
            self.assertFalse(launch.free_port("llamacpp", lambda t, p=None: said.append(t)))
        kill.assert_not_called()
        stop.assert_not_called()
        self.assertIn("close it first", said[0])

    def test_another_model_server_started_from_here_makes_room(self):
        downs = iter([False, True])
        record = {"kind": "ollama", "server": "ollama", "base": "http://127.0.0.1:8080/v1"}
        with patch.object(servers, "port_down", lambda *a, **k: next(downs, True)), \
                patch.object(servers, "kind_of", lambda *a, **k: "ollama"), \
                patch.object(launch, "mine", lambda **k: record), patch.object(launch, "release") as release:
            self.assertTrue(launch.free_port("llamacpp", lambda t, p=None: None))
        release.assert_called_once()
        self.assertEqual(release.call_args[0][0], record)

    def test_a_model_server_started_by_hand_is_left_alone(self):
        said = []
        with patch.object(servers, "port_down", lambda *a, **k: False), \
                patch.object(servers, "kind_of", lambda *a, **k: "ollama"), \
                patch.object(launch, "mine", lambda **k: None), \
                patch.object(launch, "release") as release, patch.object(launch, "stop") as stop:
            self.assertFalse(launch.free_port("llamacpp", lambda t, p=None: said.append(t)))
        release.assert_not_called()
        stop.assert_not_called()
        self.assertIn("outside maxedcode", said[0])


class Ours(unittest.TestCase):
    """What a start from here brought up is closed by the next start from here; the user's own servers never."""
    def setUp(self):
        launch.save_state({})

    def test_the_record_holds_only_while_the_same_process_listens(self):
        with patch.object(launch, "listener", lambda port: 111):
            launch.keep_ours({"kind": "llamacpp", "server": "llamacpp", "base": "http://127.0.0.1:8080/v1"})
        with patch.object(servers, "port_down", lambda *a, **k: False):
            with patch.object(launch, "listener", lambda port: 111):
                self.assertEqual(launch.mine("llamacpp")["kind"], "llamacpp")
                self.assertIsNone(launch.mine("lmstudio"))
            with patch.object(launch, "listener", lambda port: 222):     # started again by hand
                self.assertIsNone(launch.mine("llamacpp"))
        with patch.object(servers, "port_down", lambda *a, **k: True):    # not running any more
            self.assertIsNone(launch.mine("llamacpp"))

    def test_a_start_closes_the_previous_start_from_here_of_another_program(self):
        prev = {"kind": "lmstudio", "server": "lmstudio", "base": "http://127.0.0.1:1234/v1", "model": "gemma"}
        with patch.object(launch, "mine", lambda *a, **k: prev), patch.object(launch, "release") as release, \
                patch.dict(launch.START, {"llamacpp": lambda *a, **k: launch._done("llamacpp", "http://127.0.0.1:8080/v1", None)}), \
                patch.object(launch, "keep_ours") as keep, patch.object(launch, "use", lambda r: True), \
                patch.object(servers, "describe", lambda *a, **k: {"kind": "llamacpp"}), \
                patch.dict(os.environ, {"MAXEDCODE_OFFLINE": ""}):
            r = launch.start("llamacpp", str(Path(_HOME.name) / "m.gguf"), 65536)
        self.assertTrue(r["ok"])
        self.assertEqual(release.call_args[0][0], prev)
        self.assertEqual(keep.call_args[0][0]["base"], "http://127.0.0.1:8080/v1")
        self.assertTrue(keep.call_args[0][0]["serve"])

    def test_release_unloads_only_what_was_loaded_from_here(self):
        cmds = []
        with patch.object(launch, "lms_cli", lambda: "lms"), patch.object(launch, "run", lambda c, *a, **k: cmds.append(c) or (0, "")), \
                patch.object(servers, "loaded_models", lambda *a, **k: [("users-own", 8192)]):
            launch.release({"kind": "lmstudio", "server": "lmstudio", "base": "http://127.0.0.1:1234/v1",
                            "model": "gemma", "serve": True}, lambda *a: None)
        self.assertEqual(cmds, [["lms", "unload", "gemma"]])      # the server holds the user's model: it stays up


class LeftRunning(unittest.TestCase):
    """A model started from here outlives the window and the terminal: both say so and can turn it off."""
    BASE = "http://127.0.0.1:8080/v1"

    def ours(self, record, loaded=()):
        state = {"ours": record, "way": {"auto:basalt": "builtin"}, "model": {"auto:basalt": "D:\\models\\Qwen4.basalt"}}
        with patch.object(launch, "load_state", lambda: state), patch.object(launch, "listener", lambda port: 7), \
                patch.object(launch.engines, "get", lambda kind, st=None: {"name": "Basalt"}), \
                patch.object(servers, "port_down", lambda *a, **k: False), patch.object(servers, "loaded_models", lambda *a, **k: list(loaded)):
            return launch.ours_now()

    def test_it_is_named_as_people_know_it(self):
        self.assertEqual(self.ours({"kind": "auto:basalt", "server": "basalt", "base": self.BASE, "pid": 7}),
                         {"kind": "auto:basalt", "base": self.BASE, "label": "Basalt", "model": "Qwen4"})

    def test_one_started_again_by_hand_is_not_ours(self):
        self.assertIsNone(self.ours({"kind": "auto:basalt", "server": "basalt", "base": self.BASE, "pid": 8}))

    def test_a_model_lm_studio_has_let_go_holds_nothing(self):
        record = {"kind": "lmstudio", "server": "lmstudio", "base": "http://127.0.0.1:1234/v1", "model": "gemma", "pid": 7}
        self.assertIsNone(self.ours(record, [("users-own", 8192)]))
        self.assertEqual(self.ours(record, [("gemma", 8192)])["model"], "gemma")

    def test_turning_it_off_never_touches_anything_else(self):
        with patch.object(launch, "mine", lambda *a, **k: None), patch.object(launch, "release") as release, patch.object(launch, "stop") as stop:
            self.assertTrue(launch.stop_ours()["ok"])
        release.assert_not_called()
        stop.assert_not_called()

    def test_the_window_waits_for_a_model_that_loads_and_names_it(self):
        from maxedcode.webapp import server
        job = {"do": "start", "kind": "auto:basalt", "model": "D:\\models\\Qwen4.basalt", "result": None}
        with patch.dict(server.LAUNCH, {"job": job}):
            self.assertEqual((server.starting(), server.model_left()), (True, "Qwen4"))
        with patch.dict(server.LAUNCH, {"job": {**job, "result": {"ok": True}}}), \
                patch.object(launch, "ours_now", lambda: {"label": "Basalt", "model": "Qwen4"}):
            self.assertEqual((server.starting(), server.model_left()), (False, "Basalt · Qwen4"))


class BeforeStart(unittest.TestCase):
    """What a start would close is told before it: the window and /local ask about it."""
    BASE = "http://127.0.0.1:8080/v1"

    def catalog(self, ours=None, **more):
        basalt = {"kind": "auto:basalt", "label": "Basalt", "base": self.BASE, "running": True, "ways": [{"id": "builtin"}],
                  "loaded": {"model": "D:\\models\\Glimmer.basalt", "ctx": 262144}, "engine": {"command": "{exe} -m {model} --port {port}"}}
        lms = {"kind": "lmstudio", "label": "LM Studio", "base": "http://127.0.0.1:1234/v1", "running": True, "loaded": {}, "ways": []}
        llama = {"kind": "llamacpp", "label": "llama.cpp", "base": self.BASE, "running": False, "loaded": {}, "ways": []}
        other = {"kind": "other", "label": "", "base": "", "running": False, "loaded": {}, "running_list": [],
                 "ways": [{"id": "own-1", "base": self.BASE}], **more}
        return {"servers": [basalt, lms, llama, other], "ours": ours}

    def test_one_started_by_hand_can_stay_beside_an_engine_that_takes_a_free_port(self):
        met = launch.before_start(self.catalog(), "auto:basalt", "builtin")
        self.assertEqual([(r["label"], r["model"], r["ctx"], r["by_app"], r["ends"]) for r in met["running"]],
                         [("Basalt", "Glimmer", 262144, False, False)])         # LM Studio holds no model: not told
        self.assertTrue(met["beside"])

    def test_it_cannot_stay_where_the_new_one_has_to_answer(self):
        self.assertFalse(launch.before_start(self.catalog(), "llamacpp", "builtin")["beside"])
        self.assertFalse(launch.before_start(self.catalog(), "other", "own-1")["beside"])

    def test_one_started_from_here_is_closed_by_the_start_itself(self):
        ours = {"kind": "auto:basalt", "base": self.BASE, "model": None}
        met = launch.before_start(self.catalog(ours), "llamacpp", "builtin")
        self.assertEqual((met["running"][0]["by_app"], met["running"][0]["ends"], met["beside"]), (True, True, True))
        # an own way whose server answers would only be connected to again: it has to be closed first
        met = launch.before_start(self.catalog(ours), "other", "own-1")
        self.assertEqual((met["running"][0]["ends"], met["beside"]), (False, False))

    def test_a_model_loaded_by_hand_in_lm_studio_stays_beside_another_one_there(self):
        cat = self.catalog()
        cat["servers"] = [{**cat["servers"][1], "loaded": {"model": "gemma", "ctx": 8192}}]
        met = launch.before_start(cat, "lmstudio", "builtin")
        self.assertEqual((met["running"][0]["ends"], met["beside"]), (False, True))

    def test_servers_no_program_here_starts_are_told_too(self):
        cat = self.catalog(running=True, running_list=[{"label": "vLLM", "base": "http://127.0.0.1:8000/v1", "model": "phi"}])
        self.assertEqual([r["label"] for r in launch.before_start(cat, "auto:basalt")["running"]], ["Basalt", "vLLM"])

    def test_two_servers_of_one_kind_are_both_seen(self):
        seen = {8080: ("basalt", "glimmer"), 9001: ("basalt", "qwen"), 9002: ("", "own")}
        described = lambda base, kind="", **k: {"online": True, "kind": seen[launch._port(base)][0], "model": seen[launch._port(base)][1]}
        with patch.object(servers, "port_down", lambda base, *a: launch._port(base) != 8080), patch.object(servers, "describe", described), \
                patch.object(servers, "listening_ports", lambda: [8080, 9001, 9002]), \
                patch.object(servers, "_probe_other", lambda port, *a: {"kind": seen[port][0], "base": f"http://127.0.0.1:{port}/v1"}):
            on = launch.status()
        self.assertEqual({k: v["model"] for k, v in on.items()},
                         {"basalt": "glimmer", "other-http://127.0.0.1:9001/v1": "qwen", "other-http://127.0.0.1:9002/v1": "own"})

    def start(self, stopped):
        done = []

        def stop(kind, say, base=None):
            done.append(("stop", kind, base))
            return {"ok": stopped, "text": "it still answers"}

        def begin(*a, **k):
            done.append(("start",))
            return launch._fail("only a test")
        with patch.object(launch, "stop", stop), patch.object(launch, "mine", lambda *a, **k: None), \
                patch.object(servers, "port_down", lambda *a, **k: False), patch.dict(launch.START, {"llamacpp": begin}), \
                patch.dict(os.environ, {"MAXEDCODE_OFFLINE": ""}):
            r = launch.start("llamacpp", "m.gguf", 65536, close=[{"kind": "auto:basalt", "base": self.BASE}])
        return done, r

    def test_what_the_person_chose_to_close_is_closed_before_the_start(self):
        self.assertEqual(self.start(True)[0], [("stop", "auto:basalt", self.BASE), ("start",)])

    def test_nothing_starts_when_it_stays_up(self):
        done, r = self.start(False)
        self.assertEqual(done, [("stop", "auto:basalt", self.BASE)])
        self.assertIn("was not closed", r["error"])


class LmStudio(unittest.TestCase):
    def setUp(self):
        self.cmds = []
        self.loaded = []

        def run(cmd, timeout=60, **kw):
            self.cmds.append(cmd)
            return 0, "  --parallel <count>  ..." if cmd[1:3] == ["load", "--help"] else ""

        class Proc:
            def poll(self_):
                return 0

        def spawn(cmd, log=None, **kw):
            self.cmds.append(cmd)
            self.loaded[:] = [(cmd[2], int(cmd[cmd.index("--context-length") + 1]))]
            return Proc()
        self.stack = [patch.object(launch, "run", run), patch.object(launch, "spawn", spawn),
                      patch.object(launch, "lms_cli", lambda: "lms"),
                      patch.object(servers, "port_down", lambda *a, **k: False),
                      patch.object(servers, "loaded_models", lambda *a, **k: list(self.loaded))]
        for p in self.stack:
            p.start()

    def tearDown(self):
        for p in self.stack:
            p.stop()

    def test_a_model_loaded_by_hand_stays_and_one_slot_is_the_default(self):
        self.loaded = [("other", 4096)]
        with patch.object(launch, "mine", lambda *a, **k: None):
            r = launch.lms_start("gemma", 32768, lambda t, p=None: None)
        self.assertTrue(r["ok"])
        self.assertFalse(any(c[1] == "unload" for c in self.cmds))
        load = next(c for c in self.cmds if c[1] == "load" and "-y" in c)
        self.assertEqual(load[:3], ["lms", "load", "gemma"])
        self.assertEqual(load[load.index("--parallel") + 1], "1")       # the default of the setting
        self.assertEqual(load[load.index("--context-length") + 1], "32768")

    def test_the_chosen_settings_and_own_flags_reach_lms_load(self):
        r = launch.lms_start("gemma", 65536, lambda t, p=None: None, opts={"gpu": "max", "parallel": "2", "args": "--ttl 600"})
        self.assertTrue(r["ok"])
        load = next(c for c in self.cmds if c[1] == "load" and "-y" in c)
        self.assertEqual(load[load.index("--gpu") + 1], "max")
        self.assertEqual(load[load.index("--parallel") + 1], "2")
        self.assertEqual(load[load.index("--ttl") + 1], "600")

    def test_nothing_reloads_when_the_choice_is_already_served(self):
        self.loaded = [("gemma", 32768)]
        r = launch.lms_start("gemma", 32768, lambda t, p=None: None)
        self.assertTrue(r["ok"])
        self.assertFalse(any(c[1] in ("load", "unload") for c in self.cmds if len(c) > 1 and c[2:3] != ["--help"]))


class LmStudioOurs(unittest.TestCase):
    def test_the_model_loaded_from_here_before_is_unloaded_by_its_id(self):
        cmds, loaded = [], [("old-from-here", 32768), ("users-own", 8192)]

        class Proc:
            def poll(self_):
                return 0

        def spawn(cmd, log=None, **kw):
            cmds.append(cmd)
            loaded.append((cmd[2], 32768))
            return Proc()
        prev = {"kind": "lmstudio", "server": "lmstudio", "base": "http://127.0.0.1:1234/v1", "model": "old-from-here"}
        with patch.object(launch, "run", lambda c, *a, **k: cmds.append(c) or (0, "--parallel")), \
                patch.object(launch, "spawn", spawn), patch.object(launch, "lms_cli", lambda: "lms"), \
                patch.object(servers, "port_down", lambda *a, **k: False), \
                patch.object(servers, "loaded_models", lambda *a, **k: list(loaded)), \
                patch.object(launch, "mine", lambda *a, **k: prev):
            r = launch.lms_start("gemma", 32768, lambda t, p=None: None)
        self.assertTrue(r["ok"])
        self.assertIn(["lms", "unload", "old-from-here"], cmds)
        self.assertFalse(any(c[1:3] == ["unload", "--all"] or c[1:3] == ["unload", "users-own"] for c in cmds))


class LmStudioOff(unittest.TestCase):
    def test_a_look_at_the_models_never_wakes_lm_studio(self):
        """`lms` starts LM Studio: with its server off the list comes from its folder, publisher/repo/file."""
        with tempfile.TemporaryDirectory() as d:
            for rel in ("pub/repo-GGUF/model-Q4.gguf", "Strata-shards/part-00001-of-00002.gguf"):
                Path(d, rel).parent.mkdir(parents=True, exist_ok=True)
                gguf(Path(d, rel), 8192)
                with open(Path(d, rel), "r+b") as f:
                    f.truncate(60_000_000)
            st = launch.load_state()
            st.pop("lms_models", None)
            launch.save_state(st)
            with patch.object(servers, "port_down", lambda *a, **k: True),                     patch.object(launch, "lms_folder", lambda: Path(d)),                     patch.object(launch, "run") as run:
                models = launch.lms_models()
            run.assert_not_called()
            self.assertEqual([m["id"] for m in models], ["pub/repo-GGUF/model-Q4.gguf"])


class Ways(unittest.TestCase):
    def setUp(self):
        launch.save_state({})

    def test_own_and_builtin_ways_in_order(self):
        launch.save_way("llamacpp", "mine 64K", "D:/AI/mine.bat")
        launch.save_way("lmstudio", "lm", "lms load x")
        ws = launch.ways("llamacpp", cli=True)
        self.assertEqual([w["source"] for w in ws], ["builtin", "own"])
        self.assertEqual(ws[1]["name"], "mine 64K")
        self.assertEqual([w["source"] for w in launch.ways("llamacpp", cli=None)], ["own"])   # no llama-server

    def test_save_edit_and_remove_an_own_way(self):
        w = launch.save_way("other", "kobold", "koboldcpp.exe --config a.kcpps", ":5001")
        self.assertTrue(w["base"].endswith(":5001/v1"))
        same = launch.save_way("other", "kobold 2", "koboldcpp.exe --config b.kcpps", "127.0.0.1:5001", w["id"])
        self.assertEqual(same["id"], w["id"])
        self.assertEqual(len(launch.own_ways()), 1)
        self.assertEqual(launch.own_ways()[0]["command"], "koboldcpp.exe --config b.kcpps")
        launch.remember("other", way=w["id"])
        launch.remove_way(w["id"])
        self.assertEqual(launch.own_ways(), [])
        self.assertNotIn("other", launch.load_state().get("way") or {})

    def test_an_address_in_any_form(self):
        self.assertEqual(launch.norm_base("", "ollama"), "http://127.0.0.1:11434/v1")
        self.assertEqual(launch.norm_base("192.168.0.10", "lmstudio"), "http://192.168.0.10:1234/v1")
        self.assertEqual(launch.norm_base("127.0.0.1:5001", "other"), "http://127.0.0.1:5001/v1")
        self.assertEqual(launch.norm_base(":8000", "other"), "http://127.0.0.1:8000/v1")
        self.assertEqual(launch.norm_base("1337", "other"), "http://127.0.0.1:1337/v1")


class Settings(unittest.TestCase):
    def test_flags_env_and_defaults(self):
        self.assertEqual(launch.opt_flags("llamacpp", {"ngl": "999", "args": "--set a=b"}),
                         ["-ngl", "999", "-np", "1", "--set", "a=b"])
        self.assertEqual(launch.opt_flags("lmstudio", {}), ["--parallel", "1"])     # one slot unless chosen
        env = launch.opt_env("ollama", {"flash": "1", "kv": "q8_0", "env": "OLLAMA_DEBUG=1 bad-name=x"})
        self.assertEqual(env, {"OLLAMA_FLASH_ATTENTION": "1", "OLLAMA_KV_CACHE_TYPE": "q8_0", "OLLAMA_NUM_PARALLEL": "1",
                               "OLLAMA_KEEP_ALIVE": "30m", "OLLAMA_DEBUG": "1"})
        self.assertEqual([o["key"] for o in launch.options("ollama")][-1], "env")     # no flags for ollama serve
        self.assertEqual(launch.options("other"), [])


class Script(unittest.TestCase):
    def test_an_own_way_runs_in_its_window_and_the_agent_follows_its_address(self):
        launched = []
        answers = iter([False, False, True])
        with patch.object(launch, "console", lambda command, **k: launched.append(command)), \
                patch.object(servers, "port_down", lambda *a, **k: True), \
                patch.object(launch, "_ready", lambda kind, base: next(answers, True)), \
                patch.object(servers, "kind_of", lambda *a, **k: "koboldcpp"), \
                patch.object(launch.time, "sleep", lambda s: None):
            r = launch.script_start("other", {"id": "own:1", "command": "koboldcpp.exe --config a.kcpps",
                                              "base": "http://127.0.0.1:5001/v1", "name": "kobold"}, lambda t, p=None: None)
        self.assertTrue(r["ok"])
        self.assertEqual((r["kind"], r["base"]), ("koboldcpp", "http://127.0.0.1:5001/v1"))
        self.assertEqual(launched, ["koboldcpp.exe --config a.kcpps"])

    def test_a_missing_script_file_is_said(self):
        self.assertIn("not there", launch.script_start("llamacpp", {"command": "D:/nope/x.bat"}, lambda *a: None)["error"])



class Programs(unittest.TestCase):
    """Programs in places of their own: found on the disks, or pointed at by the user; servers on other ports."""
    def setUp(self):
        launch.save_state({})
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def make(self, *parts):
        path = self.root.joinpath(*parts)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", encoding="utf-8")
        return path

    def test_find_programs_looks_through_the_folders_and_keeps_what_it_found(self):
        llama = self.make("tools", "llama", "bin", "llama-server" + launch.EXE)
        self.make("node_modules", "x", "ollama" + launch.EXE)                 # a skipped folder
        kobold = self.make("ai", "koboldcpp_cu12" + (launch.EXE or ".py"))
        with patch.object(launch.shutil, "which", lambda name: None), patch.object(launch, "ollama_cli", lambda: None),                 patch.object(launch, "lms_cli", lambda: None):
            found, kobolds = launch.find_programs(10, roots=[(self.root, 4)])
        self.assertEqual(found, {"llamacpp": str(llama)})
        self.assertEqual(kobolds, [str(kobold)])
        self.assertEqual(launch.load_state()["paths"]["llamacpp"], str(llama))
        self.assertEqual(launch.llama_cli(), str(llama))
        self.assertEqual([e["exe"] for e in launch.engines.every()], [str(kobold)])         # an engine of its own

    def test_llama_models_leave_out_projectors_and_twins(self):
        models = self.root / "models"
        own = models / "pub" / "repo" / "model-Q4.gguf"
        packed = models / "IQ3" / "packed-00001-of-00002.gguf"
        for f in (own, packed, models / "pub" / "repo" / "model.mmproj-f16.gguf", models / "copy" / "model-Q4.gguf"):
            f.parent.mkdir(parents=True, exist_ok=True)
            gguf(f, 8192)
            with open(f, "r+b") as h:
                h.truncate(60_000_000)
        with patch.object(launch, "gguf_dirs", lambda: [models]):
            names = [m["name"] for m in launch.llama_models()]
        self.assertEqual(sorted(names), ["model-Q4", "packed"])   # the projector and the twin copy are gone; the split model once

    def test_a_picked_file_must_be_the_programs_own(self):
        llama = self.make("llama-server" + launch.EXE)
        other = self.make("notepad" + launch.EXE)
        self.assertEqual(launch.set_path("llamacpp", str(other)), None)
        self.assertEqual(launch.set_path("llamacpp", f'"{llama}"'), str(llama))
        self.assertEqual(launch.check_path("llamacpp", str(self.make("Strata", "engine", "x.txt"))), None)

    def test_a_port_that_asks_for_a_login_is_no_model_server(self):
        import urllib.error

        def refuse(*a, **k):
            raise urllib.error.HTTPError("u", 401, "login", {}, None)
        with patch.object(servers, "model_ids", refuse):
            self.assertIsNone(servers._probe_other(3091, "", 0.3))


class StrataInstalled(unittest.TestCase):
    """Strata counts as installed only when something of it runs: a first setup that never finished leaves
    ~/.strata (data/state.json "complete": false, an empty models folder) and Programs\\Strata\\control - on such a
    PC the window said "installed, not running" and nothing could start it."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.home, self.local = root / "home", root / "local"
        (self.home / ".strata" / "data").mkdir(parents=True)
        (self.home / ".strata" / "models").mkdir()
        (self.home / ".strata" / "data" / "state.json").write_text('{"complete": false}', encoding="utf-8")
        (self.local / "Programs" / "Strata" / "control").mkdir(parents=True)
        self.src = None
        for p in (patch.object(Path, "home", lambda: self.home),
                  patch.dict(os.environ, {"LOCALAPPDATA": str(self.local), "ProgramFiles": str(root / "pf")}),
                  patch.object(servers.shutil, "which", lambda name: None),
                  patch.object(servers, "_which", lambda name, *more: None),
                  patch.object(servers, "picked", lambda kind: None),
                  patch.object(servers, "strata_source", lambda: self.src),
                  patch.object(servers.sys, "platform", "win32" if os.name == "nt" else "linux")):
            p.start()
            self.addCleanup(p.stop)

    def kinds(self):
        return [x["kind"] for x in servers.installed()]

    def test_leftovers_of_a_first_setup_are_no_install(self):
        self.assertIsNone(servers.strata_app())
        self.assertIsNone(servers.strata_program())
        self.assertNotIn("strata", self.kinds())
        import install
        self.assertFalse(install.strata_installed())

    @unittest.skipUnless(os.name == "nt", "the desktop app's folder is a Windows one")
    def test_the_desktop_app_counts_and_is_said_how_to_start(self):
        (self.local / "Programs" / "Strata" / "BUNDLE.json").write_text("{}", encoding="utf-8")
        self.assertEqual(servers.strata_app(), self.local / "Programs" / "Strata")
        entry = next(x for x in servers.installed() if x["kind"] == "strata")
        self.assertIsNone(entry["start"])                 # the app is never started from here
        self.assertIn("Strata app", entry["how"])

    def test_a_source_install_counts_and_starts_with_strata_launch(self):
        self.src = self.home / "Strata"
        (self.src / "bin").mkdir(parents=True)
        (self.src / "strata.py").write_text("", encoding="utf-8")
        self.assertEqual(servers.strata_program(), str(self.src))
        entry = next(x for x in servers.installed() if x["kind"] == "strata")
        self.assertEqual(entry["path"], str(self.src))
        if os.name == "nt":
            self.assertEqual(entry["start"][-1], "launch")


class Start(unittest.TestCase):
    def test_an_unknown_kind_and_offline_answer_with_words(self):
        self.assertFalse(launch.start("vllm")["ok"])
        with patch.dict(os.environ, {"MAXEDCODE_OFFLINE": "1"}):
            self.assertIn("offline", launch.start("lmstudio", "m", 32768)["error"])

    def test_a_crash_inside_an_adapter_is_an_error_not_a_traceback(self):
        with patch.dict(launch.START, {"ollama": lambda *a, **k: 1 / 0}), \
                patch.dict(os.environ, {"MAXEDCODE_OFFLINE": ""}):
            r = launch.start("ollama", "m", 32768)
        self.assertFalse(r["ok"])
        self.assertIn("ZeroDivisionError", r["error"])

@unittest.skipUnless(os.name == "nt", "consoles are Windows' own")
class BackgroundTests(unittest.TestCase):
    def test_what_a_server_starts_opens_no_window(self):
        """A server gets a console without a window, which a program it starts shares (detached: a window for each)."""
        child = "import ctypes; print(ctypes.windll.kernel32.GetConsoleWindow(), flush=True)"
        server = f"import subprocess, sys; subprocess.run([sys.executable, '-c', {child!r}])"
        with tempfile.TemporaryDirectory() as d:
            log = Path(d) / "log.txt"
            launch.spawn([sys.executable, "-c", server], log=str(log)).wait(30)
            window = int(log.read_text().strip())
        self.assertEqual(window, 0)


if __name__ == "__main__":
    unittest.main()


class ServerDown(unittest.TestCase):
    """The model server in the settings is off here: the terminal and the window offer the same ways to start it."""

    def test_the_server_in_use_is_read_fresh_from_the_settings(self):
        from maxedcode.settings import configs
        with tempfile.TemporaryDirectory() as d, patch.object(configs, "SETTINGS", Path(d, "settings.json")), \
                patch.object(configs, "SERVER", Path(d, "connection.json")), patch.dict(os.environ, {"AGENT_BASE_URL": "", "AGENT_SERVER": ""}):
            Path(d, "connection.json").write_text('{"base_url": "http://127.0.0.1:8080/v1", "server": "basalt"}', encoding="utf-8")
            self.assertEqual(launch.current_server(), ("http://127.0.0.1:8080/v1", "basalt"))
            Path(d, "settings.json").write_text('{"base_url": "http://127.0.0.1:11434/v1", "server": "Ollama"}', encoding="utf-8")
            self.assertEqual(launch.current_server(), ("http://127.0.0.1:11434/v1", "ollama"))     # settings.json wins

    def test_off_here_the_window_gets_the_same_start_again(self):
        basalt = {"kind": "auto:basalt", "label": "Basalt", "base": "http://127.0.0.1:8080/v1", "installed": True,
                  "running": False, "ways": [{"id": "builtin"}], "models": []}
        catalog = {"servers": [basalt], "recent": [{"kind": "auto:basalt", "label": "Basalt", "way": "builtin",
                                                    "model": "C:\\models\\Mistral-5-Nano.basalt", "name": "", "ctx": 262144}]}
        with patch.object(launch, "current_server", lambda: ("http://127.0.0.1:8080/v1", "koboldcpp")), \
                patch.object(launch, "is_down", lambda base: True), patch.object(launch, "load_state", lambda: {"searched": True}), \
                patch.object(launch, "catalog", lambda: catalog):
            d = launch.down_answer()
        self.assertEqual((d["down"], d["label"], d["program"]), (True, "Basalt", {"kind": "auto:basalt", "label": "Basalt"}))
        self.assertEqual((d["again"]["what"], d["again"]["ctx"], d["again"]["way"]), ("Mistral-5-Nano", 262144, "builtin"))
        with patch.object(launch, "current_server", lambda: ("http://127.0.0.1:8080/v1", "")), patch.object(launch, "is_down", lambda base: False):
            self.assertEqual(launch.down_answer(), {"down": False, "base": "http://127.0.0.1:8080/v1"})

    def test_only_a_server_on_this_computer_is_asked(self):
        from maxedcode.webapp import server
        asked = []
        with patch.object(launch, "server_settings", lambda: ("https://api.openai.com/v1", "openai", "", None)), \
                patch.object(servers, "port_down", lambda base: asked.append(base) or True):
            self.assertEqual(server.model_state(), {"base": "https://api.openai.com/v1", "kind": "openai", "local": False, "up": None, "ctx": 0, "model": "", "ours": None})
        with patch.object(launch, "server_settings", lambda: ("http://127.0.0.1:8080/v1", "basalt", "", None)), \
                patch.object(servers, "offline", lambda: False), patch.object(servers, "port_down", lambda base: asked.append(base) or True):
            self.assertEqual(server.model_state()["up"], False)
        self.assertEqual(asked, ["http://127.0.0.1:8080/v1"])


class OllamaImport(unittest.TestCase):
    """A GGUF model of the model folders shows in Ollama's list and goes into Ollama at its first start, by hard
    links: a 100 GB model is never copied."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.models = self.root / "models" / "Qwen3.8-Flash-Next-125B-Q4_K_XL"
        self.models.mkdir(parents=True)
        for i in (1, 2):
            (self.models / f"Qwen3.8-Flash-Next-UD-Q4_K_XL-0000{i}-of-00002.gguf").write_bytes(bytes([i]) * 1000)
        (self.models / "mmproj-F16.gguf").write_bytes(b"p" * 100)
        self.ollama = self.root / "ollama"
        (self.ollama / "blobs").mkdir(parents=True)
        self.first = self.models / "Qwen3.8-Flash-Next-UD-Q4_K_XL-00001-of-00002.gguf"
        self.addCleanup(self.tmp.cleanup)

    def test_its_name_and_its_parts(self):
        self.assertEqual(launch.ollama_name(self.first), "qwen3.8-flash-next-ud-q4_k_xl")
        self.assertEqual([p.name[-20:] for p in launch.gguf_parts(self.first)], ["-00001-of-00002.gguf", "-00002-of-00002.gguf"])
        self.assertEqual(launch.gguf_projector(self.first).name, "mmproj-F16.gguf")

    def test_listed_until_ollama_has_it(self):
        import shutil
        blobs = self.ollama / "blobs"
        with patch.object(launch, "ollama_dir", lambda: self.ollama), patch.object(launch, "BLOB_MIN", 500), \
                patch.object(launch, "gguf_files", lambda: [(self.first, 2000)]):
            offered = launch.ollama_importable([])
            self.assertEqual([(m["name"], m["import"], m["vision"]) for m in offered], [("Qwen3.8-Flash-Next-UD-Q4_K_XL", True, True)])
            self.assertEqual(launch.ollama_importable([{"id": "qwen3.8-flash-next-ud-q4_k_xl:latest"}]), [])   # its name
            os.link(self.first, blobs / "sha256-a")                                 # its file is one of Ollama's blobs
            self.assertEqual(launch.ollama_importable([]), [])
            (blobs / "sha256-a").unlink()
            for i, part in enumerate(launch.gguf_parts(self.first)):                 # a copy imported by hand
                shutil.copy(part, blobs / f"sha256-{i}")
            self.assertEqual(launch.ollama_importable([]), [])

    def test_the_import_links_every_file_and_creates_the_model(self):
        import hashlib
        ran = []
        with patch.object(launch, "ollama_dir", lambda: self.ollama), patch.object(launch, "ollama_cli", lambda: "ollama"), \
                patch.object(launch, "run", lambda cmd, **kw: ran.append(cmd) or (0, "success")):
            name, err = launch.ollama_import(str(self.first), lambda text, pct=None: None)
        self.assertEqual((name, err), ("qwen3.8-flash-next-ud-q4_k_xl", ""))
        for f in [*launch.gguf_parts(self.first), self.models / "mmproj-F16.gguf"]:
            blob = self.ollama / "blobs" / f"sha256-{hashlib.sha256(f.read_bytes()).hexdigest()}"
            self.assertTrue(blob.exists())
            self.assertTrue(os.path.samefile(blob, f))                         # a link, not a copy
        self.assertEqual(ran[0][1:3], ["create", "qwen3.8-flash-next-ud-q4_k_xl"])
        modelfile = Path(ran[0][-1]).read_text(encoding="utf-8").splitlines()
        parts = launch.gguf_parts(self.first)                                  # every part: Ollama finds no other one
        self.assertEqual(modelfile, [f"FROM {parts[0]}", f"FROM {parts[1]}", f"FROM {self.models / 'mmproj-F16.gguf'}"])

    def test_a_projector_ollama_refuses_leaves_the_model_without_it(self):
        ran = []
        answers = iter([(1, "unsupported projector"), (0, "success")])
        with patch.object(launch, "ollama_dir", lambda: self.ollama), patch.object(launch, "ollama_cli", lambda: "ollama"), \
                patch.object(launch, "run", lambda cmd, **kw: ran.append(Path(cmd[-1]).read_text(encoding="utf-8")) or next(answers)):
            name, err = launch.ollama_import(str(self.first), lambda text, pct=None: None)
        self.assertEqual(err, "")
        self.assertEqual(ran[-1].strip().splitlines(), [f"FROM {p}" for p in launch.gguf_parts(self.first)])


class ModelsFile(unittest.TestCase):
    """configs/models.json: every program, the models it runs, its active one; a model written by hand shows."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        for name, value in (("state_file", lambda: Path(self.tmp.name) / "launch.json"),
                            ("models_file", lambda: Path(self.tmp.name) / "models.json")):
            p = patch.object(launch, name, value)
            p.start()
            self.addCleanup(p.stop)

    def read(self):
        import json
        return json.loads((Path(self.tmp.name) / "models.json").read_text(encoding="utf-8"))

    def test_the_active_model_and_contexts_live_there_not_in_launch_json(self):
        import json
        launch.remember("auto:basalt", model="C:/m/Mistral.basalt", ctx=262144, way="builtin")
        self.assertEqual(self.read()["auto:basalt"]["active"], "C:/m/Mistral.basalt")
        self.assertEqual(self.read()["auto:basalt"]["models"][0]["ctx"], 262144)
        state = json.loads((Path(self.tmp.name) / "launch.json").read_text(encoding="utf-8"))
        self.assertNotIn("model", state)
        self.assertNotIn("ctx", state)
        self.assertEqual(launch.load_state()["model"], {"auto:basalt": "C:/m/Mistral.basalt"})

    def test_an_active_model_changed_by_hand_is_the_one_used(self):
        import json
        launch.remember("ollama", model="qwen4:35b-a3b")
        data = self.read()
        data["ollama"]["active"] = "qwen4:35b-a3b-q4"
        (Path(self.tmp.name) / "models.json").write_text(json.dumps(data), encoding="utf-8")
        self.assertEqual(launch.load_state()["model"]["ollama"], "qwen4:35b-a3b-q4")

    def test_a_look_writes_what_was_found_and_keeps_what_was_written_by_hand(self):
        import json
        (Path(self.tmp.name) / "models.json").write_text(json.dumps({"ollama": {"label": "Ollama", "active": "", "models": [
            {"id": "my-model:latest", "name": "my model", "max_ctx": 131072},
            {"id": "gone:latest", "name": "gone", "found": True}]}}), encoding="utf-8")
        found = [{"id": "qwen4:35b-a3b", "name": "qwen4:35b-a3b", "size": 52_200_000_000, "max_ctx": 1048576}]
        own = launch.own_models("ollama", found, launch.read_models())
        self.assertEqual([(m["id"], m["own"], m["max_ctx"]) for m in own], [("my-model:latest", True, 131072)])
        launch.write_models_list([{"kind": "ollama", "label": "Ollama", "models": found + own}])
        rows = self.read()["ollama"]["models"]
        self.assertEqual([(m["id"], m.get("found", False)) for m in rows], [("qwen4:35b-a3b", True), ("my-model:latest", False)])
        self.assertEqual(rows[0]["size_gb"], 52.2)


class ReasoningSwitch(unittest.TestCase):
    """Start models -> Reasoning: which models can answer without thinking, and what the agent sends then."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        for p in (patch.object(configs, "MODELS", root / "models.json"), patch.object(launch, "models_file", lambda: configs.MODELS),
                  patch.object(launch, "state_file", lambda: root / "launch.json")):
            p.start()
            self.addCleanup(p.stop)

    def test_which_models_have_it(self):
        programs = [{"kind": "auto:basalt", "running": True, "base": "http://127.0.0.1:8080/v1", "loaded": {"model": "nano"}, "models": [
            {"id": "a", "name": "Qwen4-35B"}, {"id": "b", "name": "gpt-oss-20b"}, {"id": "c", "name": "Nano"},
            {"id": "d", "name": "Nano2", "loaded": True}, {"id": "e", "name": "Told"}]}]
        mine = {"auto:basalt": {"models": [{"id": "a", "think": False}, {"id": "e", "levels": ["none", "on"]}]}}
        with patch.object(launch.efforts, "detect", return_value=["none", "low", "high"]) as asked:
            launch.with_thinking(programs, mine)
        asked.assert_called_once_with("http://127.0.0.1:8080/v1", "", "nano", "basalt")       # only the one that runs
        models = {m["id"]: m for m in programs[0]["models"]}
        self.assertEqual({k: m.get("think") for k, m in models.items()}, {"a": False, "b": None, "c": None, "d": True, "e": True})
        launch.write_models_list([{**programs[0], "label": "Basalt"}])
        kept = {m["id"]: m for m in launch.read_models()["auto:basalt"]["models"]}
        self.assertEqual(kept["d"]["levels"], ["none", "low", "high"])            # known when it does not run, too
        self.assertIn("$schema", json.loads(configs.MODELS.read_text(encoding="utf-8")))

    def test_the_switch_is_found_for_the_model_in_use(self):
        here = "http://127.0.0.1:8080/v1"
        launch.save_state({"model": {"auto:basalt": "C:/m/a.basalt", "ollama": "x"}})
        launch.set_switch("auto:basalt", "C:/m/a.basalt", "think", False)
        launch.set_switch("ollama", "q:latest", "think", False)
        self.assertTrue(launch.thinking_off(here, "a", "basalt"))
        self.assertTrue(launch.thinking_off("http://127.0.0.1:11434/v1", "q", "ollama"))
        self.assertFalse(launch.thinking_off("http://127.0.0.1:11434/v1", "x", "ollama"))
        self.assertFalse(launch.thinking_off("http://10.0.0.5:8080/v1", "a", "basalt"))      # another computer's
        launch.save_state({"model": {"auto:basalt": "C:/m/b.basalt"}})
        self.assertFalse(launch.thinking_off(here, "b", "basalt"))

    def test_off_sends_none_whatever_level_is_chosen(self):
        from maxedcode.settings import config
        launch.save_state({"model": {"auto:basalt": "a"}})
        with patch.object(config, "BASE_URL", "http://127.0.0.1:8080/v1"), patch.object(config, "SERVER_KIND", "basalt"), \
                patch.object(config, "MODEL", "qwen4"), patch.object(config, "_EFFORTS_FOR", None), \
                patch.object(config, "_ANNOUNCED", False), patch.object(config, "SERVER_EFFORTS", []), \
                patch.object(servers, "advertised_efforts", return_value=["none", "low", "high"]) as levels:
            for on, want in ((False, {"low": "none", "high": "none", "ultra": "none"}), (True, {"low": "low", "high": "high", "ultra": "high"})):
                launch.set_switch("auto:basalt", "a", "think", on)
                config.detect_server_efforts()
                self.assertEqual({e: config.wire_effort(e) for e in want}, want)
            launch.set_switch("auto:basalt", "a", "think", False)
            levels.return_value = ["low", "high"]                  # it always thinks: nothing to switch off
            config.detect_server_efforts()
            self.assertEqual(config.wire_effort("high"), "high")


class OllamaImportWithMtp(OllamaImport):
    """An MTP head next to a model (mtp-<model>-<quant>.gguf) goes in with it as DRAFT, by its switch in models.json."""

    def setUp(self):
        super().setUp()
        self.head = self.models / "mtp-Qwen3.8-Flash-Next-Q8_0.gguf"
        self.head.write_bytes(b"m" * 300)
        for name, value in (("models_file", lambda: self.root / "models.json"), ("gguf_dirs", lambda: [self.root / "models"])):
            p = patch.object(launch, name, value)
            p.start()
            self.addCleanup(p.stop)

    def test_the_head_of_its_family_is_found_and_on(self):
        m = {"id": str(self.first), "name": "Qwen3.8-Flash-Next-UD-Q4_K_XL", "import": True}
        launch.with_mtp([m], {})
        self.assertEqual((Path(m["mtp"]).name, m["use_mtp"]), ("mtp-Qwen3.8-Flash-Next-Q8_0.gguf", True))
        self.assertIsNone(launch.mtp_for("Qwen4-35B-A3B-Q4_K_XL", [self.head]))
        launch.set_switch("ollama", str(self.first), "use_mtp", False)                       # the switch in Start models
        self.assertIsNone(launch.mtp_choice(self.first))
        launch.set_switch("ollama", str(self.first), "use_mtp", True)
        self.assertEqual(launch.mtp_choice(self.first), self.head)

    def test_the_import_takes_it_as_draft_or_goes_in_without_it(self):
        ran, answers = [], iter([(0, "success")])
        with patch.object(launch, "ollama_dir", lambda: self.ollama), patch.object(launch, "ollama_cli", lambda: "ollama"), \
                patch.object(launch, "run", lambda cmd, **kw: ran.append((cmd[2], Path(cmd[-1]).read_text(encoding="utf-8"))) or next(answers)):
            name, err = launch.ollama_import(str(self.first), lambda text, pct=None: None, self.head)
        self.assertEqual(name, "qwen3.8-flash-next-ud-q4_k_xl-mtp")
        self.assertIn(f"DRAFT {self.head}", ran[0][1])
        answers = iter([(1, "unsupported draft architecture"), (0, "success")])
        ran.clear()
        with patch.object(launch, "ollama_dir", lambda: self.ollama), patch.object(launch, "ollama_cli", lambda: "ollama"), \
                patch.object(launch, "run", lambda cmd, **kw: ran.append((cmd[2], Path(cmd[-1]).read_text(encoding="utf-8"))) or next(answers)):
            name, err = launch.ollama_import(str(self.first), lambda text, pct=None: None, self.head)
        self.assertEqual((name, err), ("qwen3.8-flash-next-ud-q4_k_xl", ""))
        self.assertNotIn("DRAFT", ran[-1][1])
