"""Own engines of the model launcher: recognised and unknown programs, models, configs, the start with a free port, the
address found by itself, a server started by hand remembered. A temporary home, a fake engine, no network."""
import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

_TMP = tempfile.TemporaryDirectory(prefix="mx-engines-", ignore_cleanup_errors=True)
HOME = Path(_TMP.name) / "home"
HOME.mkdir()
os.environ.update(AGENT_HOME=str(HOME), USERPROFILE=str(HOME), HOME=str(HOME))
os.environ.pop("MAXEDCODE_OFFLINE", None)          # the fake engine is a real local server: the starts must reach it
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from maxedcode.models import engines, launch, servers  # noqa: E402
from maxedcode.settings import appsettings  # noqa: E402

FAKE = '''
import json, sys, time
from http.server import BaseHTTPRequestHandler, HTTPServer
a = sys.argv
port = int(a[a.index("--port") + 1]) if "--port" in a else 0
model = a[a.index("--model") + 1] if "--model" in a else "script-model"
if "broken" in model:
    sys.exit("not enough memory for this model")
t0 = time.time()
class H(BaseHTTPRequestHandler):
    def log_message(self, *x): pass
    def do_GET(self):
        ok = time.time() - t0 > 1.5
        body = {"/v1/models": {"data": [{"id": model}]}, "/health": {"service": "basalt", "loaded": ok, "max_context": 65536}}.get(self.path)
        data = json.dumps(body or {}).encode()
        self.send_response(200 if body else 404)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)
s = HTTPServer(("127.0.0.1", port), H)
print("listening", s.server_port, "args", a[1:], flush=True)
s.serve_forever()
'''


def quiet(text, pct=None):
    pass


class Case(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        launch.save_state({})
        for target, name, value in ((engines, "MIN_MODEL", 10), (launch, "gguf_dirs", lambda: [])):
            p = patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def make(self, *parts, text="x" * 20):
        path = self.root.joinpath(*parts)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def basalt(self, version="0.10.0"):
        return self.make("ai", f"basalt-v{version}-windows-x64", "bin", "basalt" + engines.EXE)


class Known(Case):
    def test_find_programs_shows_basalt_with_its_models_and_configs(self):
        self.basalt("0.7.2")
        new = self.basalt()
        model = self.make("ai", "qwen", "Qwen4.basalt")
        self.make("ai", "qwen", "tuned.json", text=json.dumps(
            {"version": 2, "models": [{"alias": "Q", "model": "Qwen4.basalt"}], "server": {"port": 8090}}))
        self.make("ai", "qwen", "gone.json", text=json.dumps({"models": [{"model": "gone.basalt"}], "server": {}}))
        self.make("ai", "qwen", "other.json", text="[1, 2")
        with patch.object(launch.shutil, "which", lambda name: None):
            launch.find_programs(10, roots=[(self.root, 4)])
        e = engines.get("auto:basalt")
        self.assertEqual(e["exe"], str(new))                                   # 0.10.0 is newer than 0.7.2
        self.assertEqual([m["id"] for m in engines.models(e)], [str(model)])
        ways = engines.ways(e)
        self.assertEqual([(w["id"][:7], w.get("name"), w.get("base")) for w in ways],
                         [("builtin", None, None), ("config:", "tuned", "http://127.0.0.1:8090/v1")])
        self.assertEqual([c[1] for c in engines.options(e)[0]["choices"]], ["Basalt 0.10.0", "Basalt 0.7.2"])
        engines.remove("auto:basalt")
        self.assertIsNone(engines.get("auto:basalt"))                          # and it stays away

    def test_a_folder_offers_what_is_in_it(self):
        self.basalt("0.7.2")
        self.basalt()
        script = self.make("ai", "Start it" + (".cmd" if os.name == "nt" else ".sh"))
        got = engines.inspect(self.root / "ai")["choices"]
        self.assertEqual([c["label"] for c in got], ["Basalt 0.10.0", "Basalt 0.7.2", script.name])
        self.assertIn("error", engines.inspect(self.make("empty", "a.txt").parent))
        self.assertIn("error", engines.inspect(self.root / "nowhere"))

    def test_the_command_line_is_quoted(self):
        line = engines.fill('"{exe}" serve "{model}" --port {port}', exe="C:/a b/x.exe", model="D:/m & n/q.basalt", port=8081)
        self.assertEqual(line, '"C:/a b/x.exe" serve "D:/m & n/q.basalt" --port 8081' if os.name == "nt"
                         else ["C:/a b/x.exe", "serve", "D:/m & n/q.basalt", "--port", "8081"])

    def test_an_unknown_program_gets_its_command_from_its_help(self):
        exe = self.make("tool" + engines.EXE)
        text = "usage\n  -m, --model FILE  a .gguf\n  --ctx-size N\n  --port N\n  --portable"
        with patch.object(engines, "console_program", lambda p: True), patch.object(launch, "run", lambda *a, **k: (0, text)):
            got = engines.inspect(exe)["engine"]
        self.assertEqual(got["command"], '"{exe}" --model "{model}" --ctx-size {ctx} --port {port}')
        with patch.object(engines, "console_program", lambda p: False):       # a window program is never run to look
            self.assertEqual(engines.inspect(exe)["engine"]["command"], f'"{exe}"')

    def test_basalt_is_told_from_strata(self):
        with patch.object(servers, "get", lambda *a, **k: None):
            self.assertEqual(servers.kind_of("http://127.0.0.1:1/v1", health={"max_context": 9, "service": "basalt"}), "basalt")
            self.assertEqual(servers.kind_of("http://127.0.0.1:1/v1", health={"loaded": False, "service": "basalt"}), "basalt")
            self.assertEqual(servers.kind_of("http://127.0.0.1:1/v1", health={"max_context": 9}), "strata")

    def test_basalt_loading_is_no_koboldcpp(self):
        # while it loads, its /health says nothing of Basalt; its answer to KoboldCpp's request names it
        def answer(version):
            return lambda url, *a, **k: {"result": "KoboldCpp", "version": version} if url.endswith("/api/extra/version") else None
        with patch.object(servers, "get", answer("1.122.1-basalt-raw")):
            self.assertEqual(servers.kind_of("http://127.0.0.1:1/v1", health={}), "basalt")
        with patch.object(servers, "get", answer("1.80")):
            self.assertEqual(servers.kind_of("http://127.0.0.1:1/v1", health={}), "koboldcpp")

    def test_a_server_started_by_hand_shows_under_one_engine(self):
        exe = self.basalt()
        launch.save_state({"engine_files": {"basalt": [str(exe)]}})
        on = {"basalt": {"base": "http://127.0.0.1:8090/v1", "model": "q", "ctx": 1000}}
        with patch.object(launch, "mine", lambda **k: None):
            self.assertTrue(engines.entry(engines.get("auto:basalt"), launch.load_state(), on)["running"])
            kept = engines.save({"name": "Mine", "command": f'"{exe}" serve --config c.json', "base": "127.0.0.1:8090"})
            st = launch.load_state()
            self.assertEqual([engines.entry(e, st, on)["running"] for e in engines.every(st)], [True, False])
        self.assertEqual(kept["base"], "http://127.0.0.1:8090/v1")

    def test_origin_climbs_to_the_script_or_the_program(self):
        script = self.make("Launch Basalt.cmd")
        exe = str(self.basalt())
        table = {5: {"ppid": 4, "name": "python", "exe": "/py", "command": "py serve/server.py"},
                 4: {"ppid": 3, "name": "basalt", "exe": exe, "command": "bin\\basalt.exe serve --config c.json"},
                 3: {"ppid": 2, "name": "cmd", "exe": "", "command": f'cmd.exe /c ""{script}" "'},
                 2: {"ppid": 1, "name": "explorer", "exe": "", "command": "explorer"}}
        got = engines.origin(5, table, lambda pid: str(self.root))
        self.assertEqual((got["command"], got["name"]), (f'"{script}"', "Launch Basalt"))
        table[3]["command"] = "cmd.exe"                     # typed by hand in a console
        got = engines.origin(5, table, lambda pid: str(self.root))
        self.assertEqual((got["command"], got["cwd"]), (f'"{exe}" serve --config c.json', str(self.root)))


class BasaltCuda(unittest.TestCase):
    """Basalt loads cuBLAS 13 at run time: its folder is found and put on PATH when the program's own folder and
    PATH do not have it (a portable copy beside the program, as on an ARM laptop: C:\\LocalModels\\cuda-13.5)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        self.exe = self.root / "basalt" / "bin" / ("basalt" + engines.EXE)
        self.exe.parent.mkdir(parents=True)
        self.exe.write_bytes(b"")
        self.env = patch.dict(os.environ, {"PATH": "", "ProgramFiles": str(self.root / "none")}, clear=False)
        self.env.start()
        for key in [k for k in os.environ if k.upper().startswith("CUDA_PATH")]:
            del os.environ[key]

    def tearDown(self):
        self.env.stop()
        self.tmp.cleanup()

    def dll(self, folder):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / engines.CUBLAS).write_bytes(b"")
        return folder

    def test_a_portable_copy_beside_the_program_goes_on_path(self):
        kind = "arm64" if engines.ARM else "x64"
        found = self.dll(self.root / "cuda-13.5" / "bin" / kind)
        self.assertEqual(engines._basalt_env(str(self.exe))["PATH"].split(os.pathsep)[0], str(found))

    def test_cuda_path_is_used(self):
        found = self.dll(self.root / "toolkit" / "bin")
        os.environ["CUDA_PATH_V13_5"] = str(self.root / "toolkit")
        self.assertEqual(engines._basalt_env(str(self.exe))["PATH"].split(os.pathsep)[0], str(found))

    def test_nothing_is_added_when_the_program_has_it_beside_it(self):
        self.dll(self.exe.parent)
        self.dll(self.root / "cuda-13.5" / "bin")
        self.assertEqual(engines._basalt_env(str(self.exe)), {})

    def test_nothing_found_adds_nothing(self):
        self.assertEqual(engines._basalt_env(str(self.exe)), {})


class Terminal(Case):
    def test_local_add_takes_a_file_or_a_folder(self):
        import asyncio
        from types import SimpleNamespace
        from maxedcode.tui.app import AgentApp
        said = []

        async def note(text, style=""):
            said.append(text)
        app = SimpleNamespace(note=note)
        self.basalt()
        asyncio.run(AgentApp._local_add_engine(app, str(self.root / "ai")))
        self.assertIn("added: Basalt 0.10.0", said[-1])
        self.assertEqual([e["recipe"] for e in engines.every()], ["basalt"])
        asyncio.run(AgentApp._local_add_engine(app, str(self.root / "nowhere")))
        self.assertIn("no such file", said[-1])


class Real(Case):
    """Starts of a fake engine: real processes on real ports."""

    def setUp(self):
        super().setUp()
        self.fake = self.make("fake_engine.py", text=FAKE)
        self.model = self.make("models", "tiny model.gguf")
        self.saved = []
        p = patch.object(appsettings, "apply", lambda c: self.saved.append(c))
        p.start()
        self.addCleanup(p.stop)

    def engine(self, **more):
        return engines.save({"name": "Fake", "command": f'"{sys.executable}" "{self.fake}" --model "{{model}}" --ctx {{ctx}} --port {{port}}',
                             "dirs": [str(self.root / "models")], "exts": "gguf", **more})

    def test_start_again_and_stop(self):
        e = self.engine()
        said = []
        r = launch.start(e["id"], model=str(self.model), ctx=16384, say=lambda t, p=None: said.append(t))
        self.addCleanup(launch.stop, e["id"])
        self.assertTrue(r["ok"], r)
        self.assertEqual((r["kind"], r["ctx"], r["model"]), ("basalt", 65536, str(self.model)))
        self.assertEqual(self.saved[-1]["base_url"], r["base"])                # the agent works with it now
        cat = launch.catalog()
        x = next(s for s in cat["servers"] if s["kind"] == e["id"])
        self.assertTrue(x["running"] and x["by_app"])
        self.assertEqual([m["loaded"] for m in x["models"]], [True])
        other = next(s for s in cat["servers"] if s["kind"] == "other")      # listed once (a real server may run on this PC)
        self.assertNotIn(r["base"], [s["base"] for s in other["running_list"]])
        self.assertEqual([(c["kind"], c["model"], c["ctx"], c["label"]) for c in cat["recent"]],
                         [(e["id"], str(self.model), 16384, "Fake")])
        old = launch.ours()["pid"]
        r = launch.start(e["id"], model=str(self.model), ctx=32768, say=quiet)      # another context: the old one goes
        self.assertTrue(r["ok"], r)
        self.assertNotEqual(launch.ours()["pid"], old)
        self.assertFalse(launch.alive(old))
        self.assertTrue(launch.stop(e["id"], base=r["base"])["ok"])
        self.assertTrue(servers.port_down(r["base"]))

    def test_a_failed_start_says_what_the_engine_said(self):
        e = self.engine()
        r = launch.start(e["id"], model=str(self.make("models", "broken.gguf")), ctx=16384, say=quiet)
        self.assertFalse(r["ok"])
        self.assertIn("not enough memory", r["error"])

    def test_a_taken_port_is_stepped_over(self):
        import socket
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            s.listen()
            port = s.getsockname()[1]
            self.assertNotEqual(engines.free_port(port), port)

    def test_a_script_needs_no_address_and_a_running_server_is_remembered(self):
        e = engines.save({"name": "Script", "command": f'"{sys.executable}" "{self.fake}"'})
        procs, port, ports = [], engines.free_port(18600), servers.listening_ports

        def console(command, cwd=None, title=""):
            procs.append(subprocess.Popen([sys.executable, str(self.fake), "--port", str(port)], stdout=subprocess.DEVNULL, cwd=cwd,
                                          creationflags=launch.NO_WINDOW))
        # only its own port is seen: a fake server of a suite that runs beside this one was taken for it
        with patch.object(launch, "console", console), \
                patch.object(servers, "listening_ports", lambda: [p for p in ports() if p == port]):
            r = launch.start(e["id"], say=quiet)
            self.assertTrue(r["ok"], r)
            again = launch.script_start(e["id"], engines.ways(e)[0], quiet)
            self.assertEqual((again["base"], len(procs)), (r["base"], 1))       # it runs already: not started twice
        self.addCleanup(procs[0].wait, 10)
        self.addCleanup(procs[0].kill)
        with patch.object(engines, "SHELLS", engines.SHELLS | {"python", "python3", Path(sys.executable).stem.lower()}):
            self.assertIsNone(engines.origin(procs[0].pid))
        table = {k: v for k, v in engines.processes().items() if k == launch.listener(launch._port(r["base"]))}
        with patch.object(engines, "processes", lambda: table):
            kept = engines.remember(r["base"])
        self.assertIn(str(self.fake), kept["command"])
        self.assertTrue(kept["name"].startswith("Basalt"))
        self.assertTrue(os.path.samefile(kept["cwd"], os.getcwd()))


if __name__ == "__main__":
    unittest.main()


class RecipesFile(unittest.TestCase):
    """configs/engines.json: the engines known by their program's file, as data a person may change or add to."""

    def setUp(self):
        import tempfile
        from maxedcode.settings import configs
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.file = Path(self.tmp.name) / "engines.json"
        p = patch.object(configs, "ENGINES", self.file)
        p.start()
        self.addCleanup(p.stop)

    def test_written_with_the_built_in_ones_then_read_as_changed(self):
        import json
        self.assertEqual(engines.recipe_of("C:/x/basalt.exe"), "basalt")
        data = json.loads(self.file.read_text(encoding="utf-8"))
        self.assertEqual(sorted(data), ["$schema", "basalt", "koboldcpp", "llama-server"])
        data["basalt"]["command"] = '"{exe}" serve "{model}" --port {port} --max-context {ctx} --kv int8'
        data["mine"] = {"label": "My engine", "file": r"my-engine(\.exe)?$", "exts": [".gguf"], "port": 9000,
                        "command": '"{exe}" --model "{model}" --port {port}', "auto": True}
        data["broken"] = {"label": "Broken", "file": "(", "command": "x"}
        self.file.write_text(json.dumps(data), encoding="utf-8")
        self.assertIn("--kv int8", engines.recipes()["basalt"]["command"])
        self.assertIs(engines.recipes()["basalt"]["env"], engines.ENV_HELPERS["cuda13"])   # the code it needs stays
        self.assertEqual(engines.recipe_of("D:/tools/my-engine.exe"), "mine")
        self.assertIn("mine", engines.auto_recipes())
        self.assertNotIn("broken", engines.recipes())                                     # a bad pattern: left out

    def test_a_built_in_engine_the_file_lacks_is_added_to_it(self):
        import json
        self.file.write_text(json.dumps({"basalt": engines.DEFAULT_RECIPES["basalt"]}), encoding="utf-8")
        engines.recipes()
        self.assertEqual(sorted(json.loads(self.file.read_text(encoding="utf-8"))), ["$schema", "basalt", "koboldcpp", "llama-server"])

    def test_a_built_in_option_the_file_lacks_is_added_to_its_engine(self):
        import json
        old = {**engines.DEFAULT_RECIPES["basalt"], "options": [o for o in engines.DEFAULT_RECIPES["basalt"]["options"] if o["key"] != "spec"]}
        self.file.write_text(json.dumps({**engines.DEFAULT_RECIPES, "basalt": old}), encoding="utf-8")
        keys = [o["key"] for o in engines.recipes()["basalt"]["options"]]
        self.assertIn("spec", keys)
        self.assertIn("spec", [o["key"] for o in json.loads(self.file.read_text(encoding="utf-8"))["basalt"]["options"]])
