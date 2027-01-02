# CLAUDE.md — maxedcode

Guidance for Claude Code and other coding agents working in this repository.

## What it is
**maxedcode** is a coding agent for Windows, macOS and Linux (x64 and ARM64) in the style of Claude Code / Cline CLI: a full-screen TUI built on `textual`, an app window (Electron + an Angular page) and a browser extension. It works with any OpenAI-compatible API: local servers (llama.cpp, Ollama, LM Studio, vLLM, Strata), a server on the network, or a cloud API (OpenAI, Claude, Gemini, OpenRouter ...). The main target is an open model with a context of 128k tokens or more, often quantized, on one graphics card; big cloud models and small windows (32k, 64k) work too, their limits follow the window (`config.output_limit`, `config.read_output_limit`, `compact.threshold`). When a server does not tell its window, 32768 is assumed: a guess too high would overflow it. Much of the code goes into using the context well, keeping the prompt cache warm and repairing malformed tool calls.

Developed on Python 3.14 (3.10+ supported), Windows + PowerShell 5.1; the agent is Python, the window's page is Angular
(`ui/`, Node.js 24 to build it), the window around it is Electron (`desktop/electron/`). Comments, docstrings, the system prompt and UI text are in English (Russian text in the code appears only in regexes that recognize Russian user phrases).

## Running
```
python install.py                          # setup wizard (arrow keys + Enter): folder, server (default Strata
                                           # 127.0.0.1:8080, model/context auto; another local / IP / URL / cloud),
                                           # model, context → connection.json + pip + shortcut. The server may be offline —
                                           # the address is saved. --yes = silent install for Strata
python install.py --configure              # only change server/model (same as: maxed configure, program\bin\configure.bat)
python install.py --launchers              # from <install>\program: launchers/README.txt/shortcuts/PATH (maxed shortcuts)
python local_agent.py                      # without a server (git clone) it first asks for the server: install.py --first-run
start.bat (repository)  |  maxed (after installation, from any folder)   # TUI (program\bin\maxed.bat in the current CMD window)
irm .../install.ps1 | iex                  # one-line install (repo root): Python + download + install.py --yes
npm i -g maxedcode; maxedcode              # npm (bin/maxedcode.js): the first run installs with nothing asked (bootstrap.ps1 +
                                           # install.py --brief --window-later: Electron comes with the first `maxedcode app`) and goes on
                                           # to what was typed; an install made before is used as it is; a package newer than the installed
                                           # version: install.py --update (never a downgrade of a self-updated install); folder —
                                           # ~\.maxedcode\npm-install.json; the wizard: maxedcode setup
maxed --update                             # look for a newer release now and install it (auto-update, see below)
```
**Auto-update** (`maxedcode/update.py`, version in `maxedcode/version.py`): at every start the CLI and the app window
ask npm for the latest version in the background (GitHub's latest release when npm does not answer); a newer one (the
`maxedcode.zip` of its GitHub release, which appears some minutes after the npm package) is unpacked into
`~\.maxedcode\update\<version>` and its packages are made sure of (`install.py --prepare`). At the next start
`local_agent.py`, before importing anything else, installs it with `install.py --update` (program files only:
connection.json, data, shortcuts, PATH stay; pip only if a package is missing, Electron only if its version changed — the
window waits 30 s for its server) and runs again on the new code. Not while another maxedcode of the install runs
(`update/running/<pid>`), never under `--print`, never for a git working copy. Off: `"auto_update": false` in
general.json (Settings → General), `MAXEDCODE_NO_UPDATE=1`, `MAXEDCODE_OFFLINE=1`. Now, without waiting for the next
start: Settings → General → "Force update" / the "Install X" button above Settings (`POST /api/update {install, force}` →
`webapp.server.update_now`: the server ends, installs and starts again as its own child on the same port and token
(`restart`), the page waits for another `boot` in `/api/ping`), or `maxed --update [--force]`; force also puts the same
version back. A release: package.json and
version.py carry the same number (`release.yml` checks it against the tag; the author's release button bumps both).
Installation (default `%LOCALAPPDATA%\Programs\maxedcode`): the root contains only `maxedcode app.bat`, `maxedcode CLI.bat`,
`README.txt`, `program\` (the whole program + `bin\maxed.bat`/`configure.bat`/`shortcuts.bat`, with `bin` on PATH;
`maxed app`, `maxed configure`, `maxed shortcuts`) and `configs\`.
**configs\** (`maxedcode/settings/configs.py`) holds every setting a person may change — by hand, in the window, or by asking
the agent (its `<env>` names the folder) — and nothing else. A section of
Settings is a file with every option in it, defaults too (`maxedcode/settings/sections.py`): `general.json`, `chat.json`,
`connection.json` (the model server; `config.json` before), `answers.json` (effort, sampling: what /effort and /sampling
write), `cloud.json`, `tools.json`, `mcp.json`, `hooks.json`, `permissions.json`, `voice.json`, `browser.json`. Next to
every JSON its `<name>.schema.json`, copied from `maxedcode/schemas/` at every start: meaning, allowed values and
**default of each option - the schema is the one place a default is written**; a new option = one entry there (plus
`sections.AGENT` when config.SETTINGS reads it, `sections.WINDOW` when the page does). `sections.prepare()` at every
start: options found in their old place (settings.json, app-config.json, state.json) move to their section, missing ones
are written, a default that changed replaces a value equal to the old default (the schema still on the disk tells it),
`version` + `sections.STEPS` change a file's layout; a broken file is left alone. Write options with `sections.write`
(lock + atomic). Also there: `settings.json` (rare options that are not in the window), `app-config.json` (the
sidebar's lists), `models.json` (every program of Start models:
its models, its `active` one, each model's last `ctx`; `"found": true` rows are rewritten at every look
(launch.write_models_list), a row without it was written by hand and is listed too, launch.own_models; load_state /
save_state read and write the active models and contexts there, not in launch.json), `engines.json` (the engine
recipes as data: engines.recipes() over DEFAULT_RECIPES, a missing built-in one - or a built-in option an engine
lacks - written in, ENV_HELPERS for what is code). MTP heads: launch.mtp_files / mtp_for (same model family) /
with_mtp give Ollama's models to import "mtp" + "use_mtp" (models.json, a hand edit wins; set_switch from the window's
switch); ollama_import writes one FROM per part (Ollama refuses a split model from its first part), the projector
and DRAFT <mtp> (name "-mtp"; refused: imported without it). Reasoning per model: launch.with_thinking (levels the server named, else
the name) gives "reasoning" + "think"; `"think": false` leaves only the level "off" (config.detect_server_efforts), `launch.json` (Start models), cloud keys nowhere here (encrypted in the data folder), `trusted_folders.json`, `texts.csv` (every interface
text; an update merges this version's texts in and keeps the person's own changes and languages: `texts.merge`). It is
next to `program\` (next to `agent\` in a git copy, git-ignored; `AGENT_HOME\configs` when AGENT_HOME is set: tests;
`MAXEDCODE_CONFIGS` names it). Setup moves the settings of earlier versions there (`program\config.json`,
`~\.maxedcode\settings.json` ...: `configs.move_old`), a start copies what is missing (`copy_old`); uninstall keeps
configs\ unless `--purge`. The window's Settings read the files again on opening and on every section switch, so a
change by hand shows at once. Data (sessions, memory, chats, models) still lives in `~\.maxedcode` (config.HOME); the
program is no longer copied there. The installer moves the old layout (program in `~\.maxedcode`)
to `~\.maxedcode\old-program` (`move_legacy`): it takes its config.json, and if the browser loads the extension folder, it leaves a
junction to the new one there; the browser bridge is re-registered (`rehost`, only if the old host.py is gone). In the git copy
(`agent\`) the launchers are not touched. App window language → `~\.maxedcode-app\lang.txt` (`/api/lang`) → `chrome/host.py`
(`ready`/`lang`) → the extension panel takes `_locales/<lang>` instead of the browser language.
With the local server off, `servers.describe` answers in 0.5 s (`port_down`): on Windows a closed port only refuses after ~2 s,
and at startup there were 7 such requests (maxed hung for 14 s). When the local server in the settings does not answer
and no other one runs to follow, the TUI says so at start (`AgentApp.server_down`: the settings file, then a choice:
start it again from launch.json's recent starts, /local, /server, open connection.json); a message sent while it is off
(`local_server_down`) stays in the input and gets the same choice.
A server that comes up later, or still loaded its model when asked, is read by itself (`config.CTX_KNOWN` = it told its window,
`MODEL_KNOWN` = its model: the name may come later than the window, so it is asked until both are there, `server_read`):
the TUI looks every 3 s (`AgentApp.watch_server`, closes the "is not running" question) and before a turn (`window_unread`);
until the server has answered once it also looks for another one on this PC every 12 s (`follow_other`, `launch.follow_target`);
headless asks again after the first reply, the window's server asks in the background and gives `ctx` and `model` in `/api/model-state`.
```
python local_agent.py --print "prompt" [--json]   # headless, no UI, everything auto-approved
python run_all_tests.py                    # regression tests (see CONTRIBUTING.md)
python tests/live_eval/runner.py <tag> [scenarios]   # live scenarios on a model server (AGENT_EVAL_URL)
```
Headless flags (maxedcode/turn/headless.py): `--output-format text|json|stream-json`, `--max-turns N`
(default `AGENT_MAX_TURNS` = 50, or `max_turns` from settings.json), `--allowed-tools grep,read_file`,
`--continue` (`-c`, resumes the last session for this cwd), `--settings <file>`, `--model`, `--base-url`,
`--api-key`, `--ctx`, `--home`, `--assume` / `--yes` (do not ask, even when the rule = ask; `--yes` also skips
dangerous commands), `--session <id>` (continue or start the session with this id — the app window keeps one per chat),
`--btw` (a side question after the session history; saves nothing).
`stream-json` emits `assistant` events (with `usage` and `model_ms`), `delta` (a new piece of reasoning/text while streaming;
`reset` — an attempt was retried), `tool_result` (with the call `id` and `ms`) and `result`
(with `model_ms`, `model_calls`, `tool_ms`, `tool_calls`, counters/time per tool).

**Linux / macOS install** (all gated by `install.WINDOWS` / `MACOS`; the Windows path is unchanged):
`curl -fsSL .../install.sh | sh` (repo root) or the same npm package (`bin/maxedcode.js` detects the OS; `package.json`
`os`: win32, linux, darwin). Both start with `installer/bootstrap.sh` (twin of bootstrap.ps1, path via `MX_PYFILE`): a
Python 3.10+ whose `venv` + ensurepip really work, else uv (official standalone installer into `~/.maxedcode/uv`,
`UV_NO_MODIFY_PATH=1`) and its Python 3.12; manual instructions only if that fails too — no sudo anywhere. Default
folder `$XDG_DATA_HOME/maxedcode` (`~/.local/share/maxedcode`), asked by the wizard (Tk window, else the console wizard
with arrow keys via termios; `install.sh` asks when it has a terminal, `MAXEDCODE_YES=1` = defaults). Layout:
`<dir>/README.txt` + `<dir>/program` with its own venv `program/.venv` (PEP 668; `python -m venv` with the setup Python,
fallback `uv venv --seed --python 3.12`; `uv pip` is used when uv is there), `program/bin/maxed` (sh, 755, LF:
`maxed app` → `--app`, `configure`, `shortcuts`, `uninstall`, everything else → local_agent.py), the link
`~/.local/bin/maxed` (a wrapper when no symlink can be made; another program's `maxed` is left alone) and, when
`~/.local/bin` is not in PATH, a marked `export PATH=...` line in the shell's start file (`$SHELL`: ~/.bashrc,
~/.zshrc, ~/.bash_profile on macOS, fish) that uninstall takes out. Shortcuts: Linux `~/.local/share/applications/
maxedcode.desktop` (app) + `maxedcode-cli.desktop` (Terminal=true), icon in `icons/hicolor/256x256/apps`; macOS
`~/Applications/maxedcode.app` (Info.plist, `Contents/MacOS/maxedcode` = `exec program/bin/maxed app`, icns by
sips + iconutil when present). The app = `local_agent.py --app`: the same Electron window as on Windows (see "App
window"), else the browser. `--update` rewrites `program/bin/maxed` and keeps the venv, the link and the menu entries /
.app (they only call `program/bin/maxed`). No `.lnk`, registry PATH, `.bat`, `move_legacy`/`rehost` there.

**Update from 1.4 and older** (the C# / WebView2 or pywebview window): `--prepare` downloads Electron (10 minutes at most,
a cut download goes on later from its `.part`), `--update` never does (the waiting window gives up after 30 s). The old
window starts its server as `--app --port N` with the output in a file: it gets the server (`window.old_window_asks`),
not a second window. `desktop\app` stays until that window is closed (`window.remove_old_window`), `install.app_links`
turns its shortcuts and taskbar pin to the new window, `main.js` copies its Local Storage once and `WindowSettings`
moves the settings in it into app-config.json. A window that dies at once (a missing library) → the
browser (`window.runs`). **Smart App Control** runs an unsigned file only when
Microsoft knows it: the official electron.exe of 44.13.3 starts, 45.8.2 was refused, so it is never signed or changed, and a
new version is first tried on a PC with it on. Refused or not downloaded: an `--app` window of Edge
(`window.edge_window`), else the browser. Electron is the only window of our own.

**App window:** one program for Windows, macOS and Linux on x64 and ARM64 — `python local_agent.py --app`
(`webapp/window.py`). Three parts:
* `desktop/electron/` — the Electron shell (plain JavaScript, no build): `main.js` (the window, its menu, title bar
  theme, shortcuts on Windows; on Windows the title bar is hidden and the system's three buttons lie over the page, `titleBar`; Electron writes a Start menu "Electron.lnk" to its bare program for every notification:
  `removeElectronShortcut` takes it away, `TOAST_ID` keeps one notification id), `preload.js` (`window.maxedcodeDesktop`: folder / file dialogs, real paths of dropped
  files, notifications, theme, browser tabs), `server.js` (reuses the server of its port or starts one), `browser-tabs.js`
  (a Browser tab of the right panel is a real browser view laid over the tab's area), `texts.js` (texts.csv for the
  window's own menus and dialogs). Electron itself is not shipped: `webapp/electron.py` downloads the official build for
  this system and processor once (checked by SHA-256) into `~/.maxedcode/electron/<version>-<system>-<arch>/`; the
  version is the one `desktop/electron/package.json` names. Without Electron (no internet, a Linux without display,
  `--browser`) the page opens in the web browser.
* `ui/` — the page: Angular 22 (standalone, zoneless, signals), built by `npm run build` into
  `agent/maxedcode/webapp/ui` (git-ignored; the release, the npm package and Maxedcode_setup bring it built, install.py
  builds it from a git copy when Node.js is there). See "Window page (ui/)" below.
* `maxedcode/webapp/server.py` — stdlib HTTP server: serves the page (`PAGE`) and answers its `/api/...` requests; the
  agent's turns run as headless subprocesses.
A folder dropped into the window gives its real path (`Desktop.pathsOfFiles`); dropped on the sidebar, it opens as a
project. Right panel (`ui/src/app/panel`): files of the chat's folder, file preview, a real terminal (`webapp/pty.py`:
ConPTY on Windows, a pseudo terminal on POSIX; drawn by xterm.js), a browser and the chat's changes with notes. Above a
drive the explorer shows "This PC" (`/api/places`, `webapp/places.py`: drives, the user's folders). Whatever a tab gives
to the chat goes through `ToChat` (`chat/composer/to-chat.ts`: a file card, a quote with its source, a picture) into the
input, never sent by itself; a `data-quote="<path>"` element lets text selected in it be quoted with its lines.
Chats without a project each get their own folder `~\.maxedcode\chats\<id>` (created per turn; an empty one is deleted;
old chats from `Documents\maxedcode` are moved at server start, `move_shared_chats`). A new project —
`~\.maxedcode\projects\<name>`; the window's localStorage keeps its own chat folders and project names.
Window modes Manual / Accept edits / Auto / Plan (default Plan): Manual and Accept edits ask in the chat — the `approval`
event in stream-json, the answer as a file in `AGENT_APPROVAL_DIR` (`headless.approval_reason`). A window turn =
`--print --output-format stream-json --session <id>` in the chat folder; Plan/Auto mode → `AGENT_MODE`, effort → `AGENT_EFFORT`;
"Settings → Connection / Answers" — `maxedcode/settings/appsettings.py`. The tool list is one list for TUI, headless and window
(`tools.catalog.session_catalog`): it is part of the system turn, and a different list used to reset the cache when
switching CLI ↔ window. The turn belongs to the server (`webapp.server.Run`), not the page: leaving the chat and reloading
do not stop it; the page comes back via `/api/watch` (turn lines from the start, then live), and `/api/stop` stops it.
Closing the window with a turn running asks (`/api/quit?check=1`): stop it and close (`&stop=1`) / let it finish in
the background / cancel. Then `/api/quit?now=1`: the server exits as soon as no turn runs, with no grace — a window
reopened onto the old server kept a downloaded update from ever installing (it installs only at a new server's start).
`update.others()` drops a `running/<pid>` file whose pid now belongs to a newer process (Windows reuses pids; a killed
turn leaves its file). Window chats (`util.WINDOW_PREFIXES`: `app-`, `session-`) live next to the terminal sessions, but the
lists are separate: `/history`, `/search` and `--continue` do not see them, and the window sees only them
(`list_sessions(window=True)`). **Temporary chats** (the ghost: the button beside "New session", Ctrl+Shift+N; `webapp/ghosts.py` = the server's side,
`maxedcode/ghost.py` = the turn's) are never written down: the chat lives in the server's memory, `run_agent` gives it to
each turn on stdin (`{"prompt", "chat"}`, env `AGENT_GHOST` = the chat's folder), `util.save_session` sends it back as a
`{"type": "ghost"}` line that `Run.pump` keeps to itself. Files tools need (outputs, logs, /undo copies, TEMP of every
child, attachments, control, the folder of a chat without a project) lie in `~\.maxedcode-app\ghost\<pid>-<hex>\<id>`:
deleted when the chat is closed, at the server's end, after a crash at the next start (`sweep`). **Whatever a turn writes
on its way goes to `config.WORK`, never to `config.HOME`** (the same folder in ordinary chats). The tool list stays the
same (prompt cache); `remember` and a message to another agent are refused, "always" holds for that chat only. An id
`ghost-...` the server does not know is refused (410), it never goes on as an ordinary chat. In the page
`ChatSession.ghost` keeps drafts, queue, mode, unseen dots and notification texts out of localStorage and the system.
`tests/test_ghost.py` runs real turns and searches every file for what was said: a new place that writes gets a step there.
The stream-json format and headless flags are the contract with the window: change them
together with `ui/src/app/chat/session/turns.ts` (and its tests). Attachments go after the typed text, one reference per
line (a quoted image path, `@path`, `[File "name" …]` for an upload): `joinMessage` writes them, `splitMessage` reads them
back into cards (`ui/src/app/chat/message/message-format.ts`),
`util.title_text` keeps them out of titles. A running turn also takes mid-turn asks through its control folder
(`AGENT_CONTROL_DIR`, `~\.maxedcode-app\control\<sid>`): `/btw` during a turn is a file there, answered between the
turn's steps in lines of its own (`btw_start`, `btw_delta` with reasoning / text as they are written, `btw` with the
whole answer; the TUI's way, out of the history). Without a turn `POST /api/btw {stream: true, id}` answers with the same
lines. The page shows it as a card over the input (`side-questions/side-dock`), never over the chat (a message sent during a turn is a file there too:
`/api/steer` → `headless.take_steer` puts it into the history as a user message between two steps, as in the TUI, and one
the turn never read comes back to the page (`steer_left`); btw files left when the turn ends are answered by the
server itself, `Run.answer_leftover_btw`), and a mode switch (`/api/mode`, `mode.json`) applies from the next step —
as the TUI's Tab switch.

## Repository and installer
`installer\bootstrap.ps1` (copied into the package next to install.py) is the first step of the installer on a bare Windows:
it looks for Python 3.10+ (registry, py, python, usual folders), skips the Python from the Microsoft Store (its entry in
AppData/HKCU goes into a private copy — the program, shortcuts and PATH "disappeared"), and if none is found installs
Python 3.12 for the user (winget, otherwise the installer from python.org); it passes the path back via a file.
A click on `build.cmd` (Windows) or `build.command` (macOS, Linux) runs `installer/build.py`, as release.yml does: it builds
the window page when it is not built or older than its source, gathers the program in `build/maxedcode/` (made anew every
time; tests, reports, `*.db`, keys, sessions and config.json do not get in there — the build fails if it finds personal
data) and packs `build/maxedcode.zip`. On Windows `installer/setup/setup.ps1` then makes `build/Maxedcode_setup.zip`:
`Maxedcode_setup.exe` (`setup.cs`, csc; the program is the resource `app.zip`; signed with a self-signed certificate
`CN=maxedcode`; the same steps: %TEMP% → `bootstrap.ps1` → `install.py` with the arguments) + `README.txt`.
`Maxedcode_setup.exe` on another PC finds or installs Python 3.10+ and runs `app\install.py` (arguments are passed through:
`Maxedcode_setup.exe --yes --base-url 192.168.0.10:1234 --model qwen3`).
`install.py` accepts the server address in any form (`192.168.0.10`, `ip:port`, `http://host/v1`, `.../chat/completions`),
picks the port itself (1234 LM Studio, 11434 Ollama, 8080 llama.cpp, 8000, 5001, 5000) and `/v1`, can scan its own /24
subnet, takes the model list and the context from the server, writes `configs\connection.json`, two launchers, README.txt,
`program\bin\*.bat` and the user's PATH (`maxed` from any folder; `--no-path`, `--no-shortcut`). It does not touch the data
(`~\.maxedcode`: sessions, memory); the old `settings.bat` is renamed to `settings.bat.old`.
Linux / macOS (see "Running"): `install.sh` + `installer/bootstrap.sh` are the setup exe there; the release also carries
`maxedcode-setup.sh` (a copy of install.sh). `maxedcode.zip` is packed by `installer/zip_program.py` (build.py), not
Compress-Archive: forward slashes, 755 + LF for `*.sh`, plus `desktop/maxedcode.png` and `bootstrap.sh`;
`update.unpack` also turns backslash names into folders and chmods `*.sh` on POSIX. Tests: `tests.yml` runs the suites on
windows/ubuntu/macos and a real `install.sh` install + uninstall on ubuntu/macos (`posix-install`).

**The installer is English only.** Everything inside `installer\` and `agent\install.py` — user-facing text, questions,
errors, comments, docstrings, and the names of generated files (`start.bat`, `configure.bat`, `README.txt`) — is written in
English (and so are the root `README.md`, `install.ps1` and `install.sh`).

## Structure
```
agent/
├─ local_agent.py        entry point: --print/-p → headless.run, otherwise AgentApp().run()
├─ install.py            setup wizard (EN): copies local_agent.py, system_prompt.md, install.py, maxedcode/ and desktop/ (next to it or ../desktop in the repo) into <install>\program; launchers to the root, bin\*.bat, PATH, shortcuts "maxedcode app"/"maxedcode CLI", the app window (Electron, webapp/electron.py); builds the window page from a git copy; moves the old layout
├─ install_gui.py        installer window (tkinter): the same steps as the console wizard install.py, the work is done by install.run_install;
│                        without Tk or with --console/--yes — console. Everything the setup says goes to %TEMP%\maxedcode-setup.log
├─ run_all_tests.py      sequential runner of the test suites (does not stop at the first failure)
├─ start.bat             launch in Windows Terminal (wt) or cmd
├─ system_prompt.md      the agent's system prompt (read by config.py)
└─ maxedcode/
   ├─ turn/              one turn of the agent: its loops, subagents, compaction, guards
   │  ├─ headless.py        --print mode: its own loop (up to max_turns) and its own exec_tool
   │  ├─ subagent.py        subagent (up to 12 steps), read-only by default; model/tools come from the agent definition
   │  ├─ ultra.py           effort `ultra` = high + staged run before the turn's first request: plan (read-only subagent) →
   │  │                     each part in its own subagent (write, up to AGENT_ULTRA_STEPS=24 steps) → check command →
   │  │                     independent reviewer → up to AGENT_ULTRA_ROUNDS=2 fix rounds; the report goes inside a
   │  │                     not-yet-sent user message (cache intact). Plan mode — a normal turn on high. A task not split is a
   │  │                     normal turn too, reviewed at its end (FinalReview, up to AGENT_ULTRA_REVIEWS=2): a read-only child
   │  │                     sees the request and undo.turn_diff (no git needed), its problems go to the main agent as claims
   │  ├─ compact.py         shared context-compaction rules for TUI and headless (prefix untouched, compaction anchor)
   │  ├─ loopguard.py       anti-loop: duplicate calls, nudge and block when there is nothing new; regression(): a check that
   │  │                     passed in this turn and failed at its last run holds the end of the turn once
   │  ├─ batch.py           how the calls of one reply run: order kept, neighbouring reads together, no command after a failed edit
   │  ├─ events.py          typed event stream for TUI/headless (EventEmitter, EventMetrics)
   │  └─ state.py           global dict S (mode, effort, tokens, cached), CMDS (slash commands), MODES/CYCLE,
   │                        EFFORTS, SPIN, VERBS, COMPACT_PROMPT, TITLES
   ├─ models/            model servers and clouds: found, started, asked
   │  ├─ servers.py         which model servers are installed/running (Strata from source, LM Studio, Ollama, llama.cpp, Jan,
   │  │                     vLLM…), their real context and loaded model, cache fields for each (cache_fields); stdlib only.
   │  │                     LM Studio / Ollama load any model a request names: every request (main turn, subagents, ultra,
   │  │                     summaries, --btw) names the loaded one (pick_model; config.follow_loaded before each TUI turn),
   │  │                     with its loaded window; the configured one only when it is loaded or nothing is
   │  │                     CLOUD — clouds for the main model (OpenAI, Claude, Gemini, DeepSeek, Groq, Mistral, xAI,
   │  │                     OpenRouter, Together, Cerebras; all via their OpenAI-compatible endpoint, no separate protocol needed):
   │  │                     the installer ("Cloud API" line), /server, the app window (Settings → Cloud: provider + API key).
   │  │                     find_base/candidates — an address in any form (IP, ip:port, URL) → the URL that responds;
   │  │                     auth_headers — the Anthropic key for /models goes in x-api-key
   │  ├─ launch.py          run a model on this PC the way each user starts it (window Settings -> Start models, the model menu
   │  │                     under the input; CLI /local, /local stop). Every program has ways to start: builtin (a model
   │  │                     + a context + the program's own settings, OPTIONS: GPU, cache format, slots, own flags, env),
   │  │                     script (own: any .bat/.sh/
   │  │                     .ps1 or command line + its address, for any program incl. "other": KoboldCpp, vLLM, Jan …),
   │  │                     run in a console of its own. The last way/model/context/settings per program and own ways:
   │  │                     configs/launch.json. A started server becomes the agent's; a dead local server is followed
   │  │                     to the only one that runs (follow_target, window + CLI start). Never wakes a program to look
   │  │                     (no `lms` while LM Studio is off), never kills an unknown program on a busy port.
   │  │                     Every start is asked about first: before_start(catalog, kind, way) = what runs, what the start closes
   │  │                     by itself ("ends"), whether the rest can stay ("beside"); start(close=[...]) closes what the person
   │  │                     chose, theirs too. Window: launch/start-question.ts (every start goes through it, POST {do: before})
   │  │                     and launch/quick-start (the small window of the model menu); CLI: AgentApp.local_close
   │  │                     Window: POST /api/launch {do: start|stop|cancel|way-save|way-remove}, GET /api/launch?job=1
   │  ├─ fit.py             the memory a model file takes with a context (GGUF / Basalt header) and what this PC has; told in the
   │  │                     question before a start (before_start "fit"), never stops one
   │  ├─ warmup.py          after a start from here a process of its own sends system + tools as a 1-token request, so the first message
   │  │                     finds them read; requests meanwhile wait for it (adapt_client -> ready; HOME/warmup.json). Its request must
   │  │                     begin as a chat's first one does (test_warmup.py compares them)
   │  ├─ engines.py         own engines of the launcher (launch.json "engines"; kind "eng:<id>", "auto:<recipe>" = found on
   │  │                     the disks): RECIPES (Basalt, KoboldCpp, llama-server) by file name, else flags from --help; a
   │  │                     command template with {exe} {model} {ctx} {port} runs hidden with a log on a free port, a command
   │  │                     without {model} runs as it is in its own window and its address is the new port that answers
   │  │                     (new_server); remember(base) = how a running server was started (its process chain). Window:
   │  │                     POST /api/launch {do: inspect|engine-save|engine-remove|remember}; CLI /local add <path>
   │  ├─ cloud.py           /cloud: cloud help; only the `task` goes out (a description of a chunk/file, not project code);
   │  │                     any number of keys/providers (accounts, keys in DPAPI; on 429/quota — the next key);
   │  │                     the agent picks the model: cloud_code action=list / note (notes "what it is good for" after web_search)
   │  ├─ efforts.py         which reasoning levels a model has: asks each server its own way, chat template, name table, a
   │  │                     refusal's text; fit() = the closest level. config.server_efforts / wire_effort use it
   │  ├─ request_compat.py  adapt_client(client): every OpenAI client goes through it. Shapes the request per cloud (no local
   │  │                     fields, no sampling for models that refuse it, max_completion_tokens, Gemini thought signatures,
   │  │                     DeepSeek reasoning_content), drops an optional field only when the server says it does not know
   │  │                     it, and remembers that per server + model for 7 days (~\.maxedcode\request_fields.json)
   │  ├─ streaming.py       stream_completion: request streaming (headless and subagents), cuts off a looping reasoning
   │  ├─ llmretry.py        retries the model request on server failure (connection/5xx/429/stream without finish_reason); the SDK does not retry on its own
   │  ├─ slots.py           how many requests the model server takes at once and how many run now (/slots, /props, LM Studio's
   │  │                     api/v1/models ...); a turn's own slot is never free: between steps it holds the cached prompt
   │  ├─ cachekey.py        stable prefix-cache key (session/subagent) and the request extra_body
   │  └─ cachedebug.py      AGENT_CACHE_DEBUG=1: where a request diverged from the previous one → cache_debug.log
   ├─ settings/          settings: their files, defaults, trust in a folder
   │  ├─ config.py          settings: settings.json (user → project → CLI → managed) → env → connection.json → defaults;
   │  │                     SYSTEM build (without memory), compaction constants, PROTECTED paths; per-model temperature/top_k/max_turns/edit_format
   │  ├─ configs.py         configs/: where every setting a person may change lives (see "Repository and installer")
   │  ├─ sections.py        the file of each Settings section, its schema (schemas/), defaults, moves of older versions
   │  ├─ appsettings.py     app window Settings → Connection / Answers: server, model (auto), temperature, effort, shared memory;
   │  │                     the last 3 servers before the current one (~\.maxedcode\recent_servers.json, no keys)
   │  └─ trust.py           a project's own .maxedcode/settings.json: only harmless keys until the folder is trusted
   │                        (`maxed --trust`, the window's button: `/api/trust`; trusted_folders.json); also !`commands` in its skills
   ├─ knowledge/         what the agent knows besides the chat
   │  ├─ memory.py          memory: MEMORY.md indexes, topic files, @import, path-scoped rules, notes,
   │  │                     README.md of folders (docs injected on first touch of a file)
   │  ├─ skills.py          skills / custom slash commands / subagent definitions (.maxedcode/skills|commands|agents)
   │  ├─ hooks.py           hooks from configs/hooks.json (7 events, stdin/stdout JSON, exit code 2 = block)
   │  ├─ repo_map.py        AST map of a Python repo with a repo_map_tokens budget, added as a separate user message
   │  └─ instruction_state.py  which path-scoped rules / folder docs have already been given to the model (survives /rewind)
   ├─ tools/
   │  ├─ __init__.py     BUILTIN (schemas of all tools), READONLY, PARALLEL_READS, EDIT_TOOLS, WRITE_PS/WRITE_PY,
   │  │                  ps_readonly(), parallel_safe()
   │  ├─ permissions.py     allow/deny/ask rules, protected paths, kind(), dangerous(), dangerous_python()
   │  ├─ tool.py            immutable tool registry: schemas, validation, parallel-safety, kind
   │  ├─ tool_validation.py normalization of tool-call arguments, required check, history cleanup, paste merging
   │  ├─ text_calls.py      tool calls a server left in the reply text, in each model family's own format; examples in code
   │  │                     blocks never run, a value's end is found by what follows it, types come from the schema
   │  ├─ schemas.py      JSON schemas of the built-in tools (what the model sees)
   │  ├─ catalog.py      fixed catalog order, compact-mode descriptions, session_catalog()
   │  ├─ shell.py        persistent PowerShell per session, protocol with an exit-code marker
   │  ├─ winjob.py       Windows job object: children end with the agent even when it is killed
   │  ├─ psprep.py       preparing a powershell command: auto-fixes ($env.X, "$d:", &&), one base64 line,
   │  │                  pre-check (syntax, unknown cmdlets/parameters → do not run, hint)
   │  ├─ readonly.py     which shell pipelines / Python snippets clearly only read (Plan mode runs those, asks the rest)
   │  ├─ writes.py       which files a shell command / Python snippet writes, moves or deletes (permissions.protected_write)
   │  ├─ code_mode.py    restricted AST interpreter of Python over the tool registry (no exec)
   │  ├─ fs.py           read_file (+folder overview, LRU cache), edit_file/patch/apply_diff/write_file, grep, diff; after writing .py — ast.parse + ruff/pyflakes
   │  ├─ runners.py      powershell (120 s timeout), py_run (60 s), background tasks bg_* with auto-notification on completion
   │  ├─ web.py          web_search (ddgs), fetch_url (PDF: pypdf; youtube.py: a video's subtitles; hidden.py: text of a page nobody
   │  │                  can see goes, text not shown now is marked; only what is sure: an unknown background hides nothing)
   │  ├─ computer.py     the user's Windows desktop (`computer_tool`, off by default): windows as text through UI
   │  │                  Automation (computer_uia.ps1; a window without controls: Windows' own OCR). A step of the model costs
   │  │                  seconds, a look 20-300 ms, so the tool looks itself: an action answers with what changed (settle, tell),
   │  │                  `control` names a control and waits for it, `steps` runs up to 12 calls and stops at the first failure,
   │  │                  a number stays with its control and is shown only where the name is not enough (Qwen4 mixed up numbers and
   │  │                  digits, and made numbers up: one that was not shown is refused). Buttons are pressed without the mouse. What is told is what a
   │  │                  person sees (`tidy`): a nameless button is called by the text in it, a field by its label, a row is one line with its
   │  │                  cells, a disabled control says so; a long list is cut in its middle, never the buttons and fields (`squeeze`). A name
   │  │                  is also looked for out of view (scrolled to), among the texts and in the picture of the window (`find_control`). Without `window` it stays in the
   │  │                  window of its last action, whatever the user opens. `pointer` tells what is under the mouse ("what is this?": typed, it waits
   │  │                  until the mouse is on something outside the chat; spoken, the place at that moment). While the user works in
   │  │                  another window (`at_work`) nothing takes their keyboard: a field is filled through UI Automation (never in
   │  │                  Chromium: its page does not learn of it) and their window is put back in front within ms (`keep_front`: Windows
   │  │                  brings the window of every pressed control to the front). A running clock is no change (`alike`). Never
   │  │                  maxedcode's own window, terminals, password fields, Win+R, the Start menu's buttons (power), password
   │  │                  managers (`computer_private`, blacked out on a picture of the screen); permissions judge each of the steps.
   │  │                  A request, typed or spoken, comes with the open windows (`with_windows`, not for a cloud model; hidden in the chat)
   │  │                  Settings: tools.json (Settings → Tools → Computer, `/computer on`), no voice needed
   │  ├─ commits.py      what cannot be taken back, for computer and browser: every press says `irreversible` true / false (demanded in
   │  │                  `check`: as an option Muse never gave it); true = it sends, pays, posts or deletes: asked about in every mode,
   │  │                  Auto too, by the name of the button (`asked`); nobody to ask: refused. No word lists. The browser helper asks
   │  │                  through `browser.ASKER`; on a page "always" is not offered: [12] is another button tomorrow
   │  ├─ computer_input.py  its mouse, keyboard and clipboard; Watch = low-level hooks while it acts: Esc stops it, the user's
   │  │                  mouse or keys make it give way (own input carries MARK); Turn = one maxedcode process at the mouse at a time
   │  ├─ peers.py        the other coding agents open on this computer, for agent_chat (do = list / send / wait) and Settings →
   │  │                  Tools (`/api/peers`): Claude Code (`claude agents --json`, a short `claude -p` passes the message on),
   │  │                  Codex (its databases, `codex queue`), Antigravity (its database, a hidden `agy --server`; a window on
   │  │                  its own takes no messages), OpenCode (its service's API). A message carries a tag, the answer is what
   │  │                  the conversation says after it. Only looks never start a program; sending asks in Manual and Plan
   │  ├─ pysrc.py        py_source — source of a library object
   │  ├─ mcp.py          MCP server client (names mcp__<server>__<tool>), servers from configs/mcp.json
   │  ├─ mcp_auth.py     OAuth sign-in of an MCP server ("auth": "oauth" / {"type": "oauth", "scopes": [...]}): the browser
   │  │                  opens its sign-in page (the TUI at start, /mcp login, Settings -> MCP servers -> Sign in:
   │  │                  /api/cli mcp-login), the code comes back to 127.0.0.1:47813/callback; tokens in
   │  │                  HOME/mcp-auth, DPAPI on Windows. A window turn without tokens reports how to sign in
   │  ├─ todo.py         todo_write: MARK, validate, copy_tasks, TaskProgressGuard
   │  └─ undo.py         checkpoints before edit/write, /undo rollback (up to 50 per session) and rewind(ts)
   ├─ webapp/            app window (--app): server.py (stdlib HTTP, turns via headless), window.py (opens the Electron
   │                     window or the browser), electron.py (downloads Electron), pty.py (terminals), app_config.py
   │                     (/api/app-config: the window's settings, in general.json, chat.json, app-config.json), ghosts.py (temporary
   │                     chats, in memory only), ui/ (the built page)
   │  └─ appcli.py          app window Settings → Tools / MCP / Hooks / Permissions / Memory: rules, MCP, hooks, memory, skills, commands, subagents, tools
   ├─ voice/             talk to it ("Jarvis", `maxed voice`, `/voice`, the two buttons by the input, Settings → Voice): a process of
   │                     its own that owns microphone and speakers (service.py: local port + token, hotkey, orb.py). Packages
   │                     (sherpa-onnx, sounddevice, pywebrtc-audio) and models go to ~/.maxedcode/voice, never into install.py's
   │                     DEPS: Settings → Voice (on/off; the one download with progress when the models are missing),
   │                     Settings → Voice, or `maxed voice install`. The models come from catalogs in install.py and can be
   │                     replaced: recognizers ASR (GigaAM v4 / Parakeet v3 / SenseVoice / Qwen3-ASR; setting `recognizer`, "" =
   │                     the spoken language's, languages.py) and voices that speak SPEECH (Supertonic 3; setting `speech`);
   │                     Silero VAD always. 320 MB to 1 GB. Only ready-made builds are installed (install.PACKAGES); WebRTC's
   │                     echo canceller is OPTIONAL: PyPI has no build for Windows on ARM, so it is built on the computer when a
   │                     compiler is there (install.can_build: Visual Studio's C++ tools / a C++ compiler; voice/wheels keeps it;
   │                     add_optional tops an older install up once, also at the service's start, .tried stops retries).
   │                     Without it the microphone looks for speech in echo.Canceller.speech(): the Kalman filter's output with
   │                     the echo it leaves suppressed (Speex-like leak estimate), else the voice hears itself and ducks. text.py — every decision about a phrase
   │                     (pure, tested; the words stop / yes / no and the ready phrases of 32 languages: phrases.json); talk.py — the conversation; engine.py/audio.py/echo.py — sound; brain.py — Local (its own
   │                     headless turns, project ~/.maxedcode/projects/Jarvis, one process started ahead: MAXEDCODE_STANDBY) or
   │                     Remote (the attached window / terminal runs the turn; web.py + ui/src/app/voice, tui.py). A yes to an
   │                     approval counts only as a plain "да"/"yes" in silence. While a turn runs, talker.py answers what is said
   │                     in a free slot of the model server (TALK) or passes it to the turn (PASS); without a free slot a ready
   │                     phrase comes at once and the turn is asked the same after its step, as a /btw (<voice-aside>). Settings: configs/voice.json.
   │                     early.py — the first step while the user still speaks: a short request without thinking gets the words so far
   │                     and may name a program to open or an open window (only names from its lists count); the turn's message then
   │                     says what is done. The list of programs is a finished exchange of its own, so the server reads it once
   │                     (Qwen4 in Basalt: 0.3 s an answer instead of 1.6). Only with computer_tool, in Auto, a local model and a second slot; setting `early`.
   │                     Off is off: started by the talk button (`start` with `session`) it ends with that talk, or 60 s after its window is gone;
   │                     from Settings / `maxed voice` / "Start with the window" it stays. stop() also ends one that still loads; Service.end
   │                     ends the process when the orb or a device hangs. No Tk menu in orb.py: an open one holds the main loop.
   │                     owner.py — "answer only me" (setting `owner`, off by default): a voiceprint from 4 read lines (owner.json, no
   │                     recording), CAM++ in sherpa-onnx, 28 MB fetched when it learns the voice; checked in Talk.allowed after text.decide; `maxed voice learn | forget`
   │                     Mute is only the microphone (never stops the turn); the window's microphone button mutes during a talk, else dictates.
   │                     A click on the orb is the same (Service.tap); the hotkey (press) and the stop button of the orb's bar silence and stop it.
   │                     Talked over (Talk.make_way): quieter at once, paused after HOLD, then dropped or read on from the same place
   ├─ chrome/            the user's own browser: extension/ (MV3, trimmed-down OpenSidekick), host.py (native messaging,
   │                     port for the agent), `python -m maxedcode.chrome on|off|status`; tool — tools/browser.py. The panel looks as
   │                     the window (panel.css repeats the colours of ui/src/styles.scss) and talks through maxedcode/voice:
   │                     host.py Voice attaches as "browser-<pid>", reads the turn aloud, ends when the panel closes; messages and
   │                     the mode of a running turn go through AGENT_CONTROL_DIR, as the window's. A changed extension gets a new
   │                     version in manifest.json: the browser reloads it then
   ├─ bundled_skills/    built-in skills (<name>/SKILL.md); only name+description in context, body loaded by the skill tool
   ├─ ghost.py           a temporary chat's turn: the chat comes on stdin and goes back on stdout, nothing of it on the disk
   ├─ util.py            T()/s() — tool schemas, clip, repair_json, tok, split_think, build_content, dur,
   │                     clipboard, frontmatter, sessions (per cwd: list/save/load/delete_session, session_title,
   │                     FTS5 search over sessions_index.db), cache_stats (/metrics), cached_tokens,
   │                     server_ctx, wire, to_cli, shift_down
   ├─ update.py          auto-update: npm (then GitHub) is asked at every start, download + --prepare, install at the next
   │                     start (install.py --update), running-instance registry; version.py — VERSION
   ├─ shelltool.py       the shell tool of this system (powershell / bash): its name, POSIX paths and environment
   ├─ plat.py            what differs between Windows, macOS and Linux outside the shell tool
   └─ tui/                the terminal's screen (textual)
      ├─ app.py          AgentApp: dialog loop, commands, compaction, confirmations, hooks, tool calls (the largest file)
      ├─ keys.py         shortcuts in any keyboard layout: every key press passes AgentApp.on_event -> normalize (ctrl+з -> ctrl+p),
      │                  so a Binding or a comparison of e.key names only the Latin letter
      ├─ widgets.py      Card (tool card), TodoPanel, TaskProgress, Prompt (input field), Chat, text selection
      ├─ aside.py        SideAnswer: a /btw question and its answer, a panel between the chat and the input (#aside in app.py)
      └─ screens.py      modal screens: Pick, HistoryScreen (/history, Del — delete),
                         CommandPalette (Ctrl+P), EditorScreen, Cloud*Screen
                         (subagent tab / another session during a turn — not a modal, but #peek in app.py)
tests/                   test_*.py, the suite list is in run_all_tests.py
desktop/electron/        the window (Electron, plain JavaScript): main.js, preload.js, server.js, browser-tabs.js, texts.js
ui/                      the window's page (Angular 22): src/app/<domain>/..., built into agent/maxedcode/webapp/ui
```
Tests: `agent/tests/`, run them all with `python agent/run_all_tests.py` (every suite gets a temporary `AGENT_HOME`:
a test never writes into the real ~/.maxedcode). The page: `npm run lint`, `npx ng test --watch=false` in `ui/`.

## Window page (ui/)
Angular 22 as angular.dev describes it: standalone components, zoneless, signals, `inject()`, `input()/output()/model()`,
`@if/@for`, a `host` object instead of decorators, `@Service()` for singletons, Signal Forms (`form(signal)` +
`[formField]`) for text fields. Build, tests and the browser workflow (`npm start` against a dev server with its own
home in `.dev/`) are in `ui/README.md`.
- Use the Angular CLI first: `npx ng g c|s|p|d|i <domain>/<name>` makes a component in a folder of its own with its
  `.ts`, `.html`, `.scss` and `.spec.ts`; migrations (`ng g @angular/core:...`), `ng lint`, `ng test`, `ng config`.
  Write by hand only what the CLI cannot make.
- Folders by domain (chat/, sidebar/, panel/, settings/, launch/, voice/ ...), never by type. One component per folder.
  A file with a class exports only that class: exported interfaces go to the domain's `interfaces/`, exported constants
  to `constants/`, exported functions to files of their own (no utils.ts).
- Questions go through `ModalService` (`shared/modal`, the CDK Dialog as in project 253: `openModal(data)` opens the
  one body `ServiceModal`, a button's `action()` gives the result, undefined when left; `confirm`, `prompt`; the
  overlay's styles are `styles/_overlay.scss`), never the browser's `confirm()` / `prompt()` or an Electron message
  box; the window's close question is asked by the page
  (`ask-close` / `page-heard` / `page-answer` in main.js and preload.js, the system box only when the page does not
  answer). Every `title` is shown by `TooltipHost` (`shared/tooltip`): it moves to `data-tip`, an icon-only element
  keeps it as its aria-label.
- The look: black (`#000`), thin lines instead of filled boxes, the accent only on what is chosen or can be done. Every
  colour, the two roundings (`--r-l`, `--r-s`), the fonts (`--sans`, `--mono`, bundled: `@fontsource-variable`) and the
  height of the top strip (`--bar`, `--bar-right`: the room of the window's buttons) are variables of `styles.scss`; no
  component writes its own. The top strips use `controls.window-bar`; what lies over them needs `-webkit-app-region: no-drag`.
- The settings (`settings-dialog`) take the whole window: the map of all sections (`settings-home`, section `home`), a
  search over `SETTINGS_PLACES` that opens the row it found (`FoundHere`), long sections in tabs (`settings-tabs`,
  `Layout.openSettings(section, tab, row)`). A row is `mx-setting-row` in a `mx-settings-group`; a new row is added to
  `SETTINGS_PLACES` as well. A change is kept at once (a text field when it is left): no Save button. What is removed can
  be taken back from the toast (`Toasts.show(text, ms, action)`), or is asked about when it could not be put back.
- `ModelServerState` (`agent-settings`) asks `/api/model-state` every 5 s (only a server on this PC: `launch.is_down`,
  0.5 s) and reloads the settings when it changes; a message sent while it is off stays in the input and
  `/api/model-down` (`launch.down_answer`, shared with the TUI's `server_down` through `launch.restart_offer`) gives
  the choices: start it again, Start models, Connection, the configs folder.
- Markup only in `.html` templates (no HTML or SVG built as text, no innerHTML), styles only in `.scss` files next to
  the component. Shared looks are mixins in `ui/src/styles` (`@use 'controls'`: buttons, fields, tags, path rows;
  `'motion'`, `'menu'`, `'settings'` ...); the global `styles.scss` holds only the theme's colours, resets and the helpers
  `.muted`, `.small`, `.grow` — a global class reaches into every component.
- Every text goes through the `language` pipe (`{{ 'key' | language }}`) or `Language.text('key')`; the texts are the
  rows of `agent/maxedcode/texts.csv` (key, en, ru; `.mac` / `.linux` variants; an installation reads its
  `configs\texts.csv`), read live by the server. No sentence of
  any language lives in a `.ts` or `.html` file. Until the user picks one, the interface is in the computer's language when texts.csv has it, else English.
- A promise nobody waits for is written `void this.load();` (`@typescript-eslint/no-floating-promises` in `ng lint`).
- Every component has a test; helpers (pure functions) have tests of their own. `ng lint` passes with no errors.

## Rules for working with code
- Minimal change, existing code style (short functions; docstrings and comments in English only; `contextlib.suppress`).
- CRLF files (`\r\n`): `tool_edit` preserves the original line endings — do not break this.
- All I/O in UTF-8; the PowerShell wrapper in `runners.py` preserves the native exit code, so a failed pytest/git shows up as an error, not as successful output. Paths in agent tools are absolute.
- The prefix (system + tools) is not rebuilt, and memory is not part of SYSTEM — otherwise the server's prefix cache resets.
- Do not include `__pycache__` in archives or copies (install.py and robocopy already ignore it).
- Tests: `python run_all_tests.py` (or `run_all_tests.bat`); the runner compiles the sources, then runs the suites sequentially; one failing suite does not stop the others; on success it offers a live smoke run in AUTO.
- Prefix cache: do NOT add user/system messages in the middle of a turn (between assistant steps) — this shifts the "last user message" boundary in the chat template and the server re-reads the whole turn. Folder docs, path-scoped rules and background-task results go through `util.attach_late()` (into the fresh tool result); the repo map is updated only at the start of a turn, before the user message.
- Textual: `push_screen(..., wait_for_dismiss=True)` — only from a worker (`/commands` go through `command()` in a worker). In `action_*` (keys) and `on_*` (message handlers) — only the callback form `push_screen(screen, callback)`, otherwise `NoActiveWorker` crashes the app (this is how Ctrl+P crashed).
- Sessions: `~/.maxedcode/sessions/<hash_cwd>/<YYYYMMDD-HHMMSS>.json`; the id is a timestamp, do not show it to the user. The title is `util.session_title()` (the first real user message, without `<env>`, `<repo_map>` and other service blocks); an empty one shows as "New session". Do not delete an open session: it is re-saved immediately. Deletion — `util.delete_session(path)` (file + child subagents + search index), only from /history (Del twice); ✕ on a tab only closes it. Unsent messages (the turn queue and the tab queue) are stored in the `queued` field of the session file and are returned to the input when it is opened.
