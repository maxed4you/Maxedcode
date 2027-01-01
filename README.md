# maxedcode

[![License: Apache-2.0](https://img.shields.io/badge/license-Apache--2.0-blue.svg)](LICENSE)
[![Windows | Linux | macOS](https://img.shields.io/badge/platform-Windows%20%7C%20Linux%20%7C%20macOS-0078D6.svg)](#what-you-need)
[![npm](https://img.shields.io/npm/v/maxedcode.svg)](https://www.npmjs.com/package/maxedcode)
[![tests](https://github.com/maxed4you/Maxedcode/actions/workflows/tests.yml/badge.svg)](https://github.com/maxed4you/Maxedcode/actions/workflows/tests.yml)

An open-source coding agent for local models and OpenAI-compatible APIs. It reads and edits your project, runs PowerShell
and Python, searches files and the web, works in your browser, talks with you by voice and remembers your chats. Use any
model you like: a small one on your own PC or a big one in the cloud, best with a context of 128k tokens or more.

It works with LM Studio, Ollama, llama.cpp, vLLM, Jan, Basalt, Strata, a server on another PC in your network, cloud APIs
(OpenAI, NVIDIA NIM, Claude, Gemini, DeepSeek, Groq, Mistral, xAI, OpenRouter ...) or any OpenAI-compatible URL.

![maxedcode app: a chat with the agent's steps, and the chat's changes in the panel on the right](.github/assets/app.png)

## One agent, three places

| | |
|---|---|
| **maxedcode app** | A window of its own: chats and projects, and a side panel with the project's files, a real terminal, a browser and the changes of each chat. The same on Windows, macOS and Linux |
| **maxedcode CLI** | The same agent in any terminal (`maxed`), and `maxed --print "..."` for scripts and CI |
| **Browser extension** | A side panel in your own Chrome or Edge: the agent reads the page you are on, clicks and types in it |

| maxedcode CLI | browser extension |
|---|---|
| [![maxedcode CLI: two failing tests found, fixed and checked](.github/assets/cli.png)](.github/assets/cli.png) | [![the maxedcode side panel finds a section of a web page and explains it](.github/assets/browser.png)](.github/assets/browser.png) |

They are one program, not three:

- **One setup.** The model server, the reasoning effort, permissions, memory, skills and MCP servers are set once and work in all
  three. Start a model from the app: the browser panel uses it at once, the terminal from its next start.
- **Chats go on.** A chat from the browser panel is in the app's list, so it can be continued there. The terminal keeps
  its own history (`/history`).
- **One voice.** Talk to the agent from the app, the terminal or the browser panel.
- **One look.** The same black, thin lines and single accent everywhere; the app and the browser panel also have a light theme.

The pictures show real runs of Muse Glimmer 1.5 30B, quantized to about 2 bits, on one 12 GB graphics card.

## Why maxedcode

Most coding agents are tuned for one big cloud model. maxedcode is tuned for the models people run at home today: open
models with a context of 128k tokens and more, often quantized to fit one graphics card. Any other model works too:

- **Fast on local servers.** The prompt stays byte-identical between requests, so llama.cpp, LM Studio, Ollama and
  vLLM reuse their prompt cache instead of reading the whole conversation again on every step.
- **Made for 128k and up.** Whole files and long command output go to the model in one step, a long task fits without
  losing its start, and the window isn't wasted: compact tool results, a token-budgeted repository map, folder docs and
  rules loaded only when a file is touched, automatic compaction when a chat outgrows it. Smaller windows (32k, 64k) still
  work: the limits shrink with them.
- **Broken tool calls get fixed.** Malformed JSON, wrong argument names, leaked markup and repeated calls are
  repaired or caught before they waste a step. PowerShell commands are checked before they run.
- **Big models get room.** With a large model and context it plans the work, delegates parts to subagents, checks
  the result with a reviewer and fixes what fails (`ultra` effort).
- **Windows first, the others too.** A persistent PowerShell session, CRLF-safe edits, cp1251 / UTF-8 detection, no
  WSL needed; the app window and its terminal work the same on Linux and macOS, on x64 and ARM64.

Tested with quantized models on a home PC (Qwen4 35B A3B and Muse Glimmer 1.5 30B with a 128k-256k context, Qwen 3.8 Flash
Next) and with smaller ones on 32-49k.

### Features

| | |
|---|---|
| **Modes** | Plan, Manual, Accept edits, Auto. Allow / deny / ask rules per tool and command, protected paths |
| **Tools** | read / edit / patch / write files, grep, PowerShell, Python, background tasks, web search and fetch, browser |
| **Start models** | start and stop a model of LM Studio, Ollama, llama.cpp, Basalt, Strata or your own engine from the app or with `/local`; it asks before it closes one that works |
| **While it works** | send a message and the agent reads it at its next step, switch the mode, or ask something on the side with `/btw` |
| **Voice** | say "Jarvis" and talk; 32 languages, speech recognition and the voice run on your PC. It can answer only your voice. Turn it on in Settings → Voice (its models, 320 MB to 1 GB, are installed from there). New, tried on Windows only |
| **Your computer** | the agent opens programs, presses buttons and types in their windows, asked in the chat or aloud; point the mouse at something and ask "what is this?". Your own window stays in front while you work, Esc stops it, it asks before it sends, pays or deletes something, password managers are never looked into. Windows only, off until you turn it on in Settings → Tools → Computer or with `/computer on` |
| **Other agents** | it sees Claude Code, Codex, Antigravity and OpenCode open on this PC, writes to them and waits for them: "when Claude is done, run the tests" |
| **Undo** | a checkpoint before every edit: `/undo` and rewind to any earlier message |
| **Memory** | `MEMORY.md` files per project and per user, path-scoped rules, `@imports` |
| **Extend** | skills, custom slash commands, subagents, hooks (7 events), MCP servers (with sign-in in the browser) |
| **Headless** | `--print` with `text`, `json` or `stream-json` output, `--continue`, `--allowed-tools`, `--max-turns` |
| **Interface** | the app and the browser panel in English or Russian, the terminal in English; every text of the app is one row of `agent/maxedcode/texts.csv`, so a language is one more column |
| **Cloud help** | `/cloud` asks a cloud model about a task while the project code stays on your PC. Off until you turn it on |

## What you need

- Windows 10 or 11, Linux, or macOS
- A model server: on this PC (LM Studio, Ollama, llama.cpp, Strata ...), on another PC in your network, or a cloud
  API key. It doesn't have to be running while you install.

Python 3.10+ is installed for you if it's missing (Windows: Python 3.12; Linux / macOS: Python 3.12 through
[uv](https://docs.astral.sh/uv/) in `~/.maxedcode/uv`, no sudo).

## Install

**PowerShell** (recommended):

```powershell
irm https://raw.githubusercontent.com/maxed4you/Maxedcode/main/install.ps1 | iex
```

**npm** (if you have Node.js 18+):

```powershell
npm install -g maxedcode
maxedcode
```

The first `maxedcode` installs itself (a minute or two, nothing is asked), takes the model server that runs on this PC
and starts. No server yet? It says so and helps you start or choose one. After `npm update -g maxedcode` the next
start updates the program and keeps your settings. `npx maxedcode` works too.

**Setup zip:** download `Maxedcode_setup.zip` from
[Releases](https://github.com/maxed4you/Maxedcode/releases/latest), extract it and run `Maxedcode_setup.exe`. It's a
short wizard.

All three find Python 3.10+ (or install Python 3.12 for you), look for a model server on this PC, install the app and
the CLI, make the shortcuts and add `maxed` to PATH. Setup never starts a model server for you: if yours isn't
running, its address is saved and maxedcode connects once you start it.

**Linux / macOS:** nothing needs to be installed first, and setup never asks for sudo.

Linux (Ubuntu and Debian come with `wget`, not `curl`):

```sh
wget -qO- https://raw.githubusercontent.com/maxed4you/Maxedcode/main/install.sh | sh
```

macOS (or any system with `curl`):

```sh
curl -fsSL https://raw.githubusercontent.com/maxed4you/Maxedcode/main/install.sh | sh
```

or the same npm package: `npm install -g maxedcode`, then `maxedcode` (it detects the system and asks nothing). In a terminal
`install.sh` asks the install folder (default `~/.local/share/maxedcode`) and the model server; then:

- the program goes to `<folder>/program` with its own Python environment `program/.venv` (the system Python is
  never changed; if it cannot make a venv, as on Debian / Ubuntu without `python3-venv`, setup uses uv and its own
  Python instead)
- `maxed` is linked in `~/.local/bin`; if that folder is not in your PATH yet, setup adds it to your shell's start
  file (`~/.bashrc`, `~/.zshrc` ...) with a marker line that `maxed uninstall` takes out again
- the app: "maxedcode" and "maxedcode CLI" in the app menu (Linux) or `~/Applications/maxedcode.app` (macOS);
  `maxed app` opens its own window (Electron, downloaded once for this computer) or, without it, a tab in your browser

No sudo is needed. `MAXEDCODE_YES=1` installs with the defaults, `MAXEDCODE_ARGS="--dir ~/tools/maxedcode"` passes
installer options.

> **About Windows warnings.** maxedcode has no paid code-signing certificate. The PowerShell and npm installs don't
> trigger SmartScreen. The app window is Electron (about 110 MB, downloaded once from its official releases). It also
> runs with Smart App Control on; if Windows refuses it on your PC, the app opens in a window of
> Microsoft Edge, or in your browser. Only the `Maxedcode_setup.exe` from the zip may show
> "Windows protected your PC": click **More info → Run anyway**. If Smart App Control blocks it, use the PowerShell or
> npm install instead.

<details>
<summary>More install options</summary>

- Wizard through the one-liner: `$env:MAXEDCODE_ASK = "1"` before the command.
- Another server: `$env:MAXEDCODE_ARGS = "--base-url 192.168.0.10:1234 --model qwen3"` before the command (works for
  `install.ps1` and npm).
- npm, with a choice of the folder, server and options: `maxedcode setup`.
- Silent install from the zip: `Maxedcode_setup.exe --yes` (add `--dir`, `--base-url`, `--model`, `--ctx`, `--no-path`,
  `--no-shortcut` as needed).

</details>

## Start

Use the **maxedcode app** or **maxedcode CLI** shortcut (desktop and Start menu), or from any terminal:

| command | what it does |
|---|---|
| `maxed` | the CLI, working in the current folder |
| `maxed app` | the app window |
| `maxed --print "fix the failing test"` | one answer, no UI (`--output-format json` / `stream-json`) |
| `maxed configure` | change the model server or model |
| `maxed shortcuts` | bring back deleted shortcuts |
| `maxed uninstall` | remove maxedcode (`--purge` also removes chats and settings) |

After an npm install, `maxedcode` works the same way as `maxed` (`maxedcode app`, `maxedcode --print ...`). Open a
**new** terminal window after installing, so it sees the updated PATH.

The install folder (`%LOCALAPPDATA%\Programs\maxedcode`) is kept simple:

```
maxedcode app.bat   the app window
maxedcode CLI.bat   the agent in a terminal
README.txt          what is what, how to change the server, the browser extension
program\            everything else
configs\            every setting, and nothing else
```

[![Settings: a map of all sections with how each is set now, and a search](.github/assets/settings.png)](.github/assets/settings.png)

Settings in the app show every section at a glance, with a search that leads to the very row. A change is kept at once.

`configs\` holds every setting you can change. Each section of Settings has its own file with every option in it, the
ones you never changed too: `general.json`, `chat.json`, `connection.json` (the model server), `answers.json`,
`cloud.json`, `tools.json` (control of the computer, other agents), `mcp.json`, `hooks.json`, `permissions.json`, `voice.json`, `browser.json`.
Next to each file is its schema (`general.schema.json` ...): what every option means, the values it takes and its
default; VS Code and other editors show it as hints while you type. `null` means "not set". Change the `.json`, not the
schema: every version writes its schemas again. Also there: `settings.json` (rare options that are not in the window),
`app-config.json` (the window's list of projects), `models.json` (every program - Basalt, Ollama, LM Studio, llama.cpp, your engines - with its models and its active one; add a model by hand),
`engines.json` (the engines and how each one starts; add one by hand), `launch.json` (Start models),
`trusted_folders.json` and `texts.csv` (every text of the interface: add a column for a
new language). Edit them by hand, in the app (Settings shows a change at once), or ask the agent to. Your chats and
memory live in `%USERPROFILE%\.maxedcode`. Updating or reinstalling keeps both; an update keeps your own changes to
`texts.csv`.

On Linux / macOS the folder (`~/.local/share/maxedcode`) holds `README.txt`, `configs/` and `program/` (with
`program/bin/maxed`, the launcher); the data is in `~/.maxedcode`. `maxed shortcuts` makes the menu entries /
`maxedcode.app` again.

## Model servers

| server | notes |
|---|---|
| LM Studio | load the model with a large enough context (`lms load <model> --context-length 131072`) |
| Ollama | setup offers to raise `OLLAMA_CONTEXT_LENGTH` (the default 4096 is too small) |
| llama.cpp | `-c` is split between `-np` slots: `-c 262144 -np 2` gives each slot 131072 |
| Basalt | found on your disks; start its models from the app or with `/local` |
| vLLM, Jan | found on this PC by setup; any OpenAI-compatible server works through its URL |
| Strata | `127.0.0.1:8080`; model and context are read at every start |
| another PC | type its address in any form: `192.168.0.10`, `192.168.0.10:1234`, `http://pc:8080/v1` (the port and `/v1` are found); that server must listen on the network |
| cloud | OpenAI, NVIDIA NIM, Anthropic (Claude), Google Gemini, DeepSeek, Groq, Mistral, xAI (Grok), OpenRouter, Together AI, Cerebras: pick one and paste your API key |
| anything else | any OpenAI-compatible URL, with or without a key |

Choose or change the server in setup, with `maxed configure`, with `/server` in the CLI, or in the app under
**Settings → Connection**. Give the model 128k of context or more if your memory allows it; 32k is the least for real work.
The bigger the model, the more you can hand it at once.

## Safety

maxedcode runs commands and edits files on your PC, so read what it is about to do:

- The app starts in **Plan** mode (read-only). **Manual** asks before every change, **Accept edits** lets file edits
  through and asks before commands, **Auto** runs on its own.
- Even in Auto, irreversible actions are stopped for your OK: download-and-run, force push, discarding uncommitted
  work, recursive deletes outside the project, disk-level operations. Writing to protected paths (`.env`, `.ssh`,
  `AppData`, plus your own `protected_paths`) is refused. Allow / deny / ask rules in `settings.json` tighten this
  further.
- A **temporary chat** (the ghost beside "New session", Ctrl+Shift+N) is never written to the disk: no history, search or
  memory. Closed, it is gone. A model server that is not on your PC may still keep what it is sent.
- Nothing leaves your PC except the requests to the model server you chose, web search / fetch when the agent uses
  them, pages opened in your browser, MCP servers you added, messages to other agents you have open (their models may be in the
  cloud), and `/cloud` requests (they carry the task, not your code).

maxedcode is provided as is, without warranty or liability: see [SECURITY.md](SECURITY.md).

## Browser extension

Open the app, go to **Settings → Browser**, turn it on, then press **Open the step-by-step guide**. The
guide shows, with screenshots, which folder to load in `chrome://extensions` (Developer mode → Load unpacked).

Then **Ctrl+E** opens the panel next to any page. Ask about the page, or say what to do on it: the agent reads, scrolls,
clicks and types in your own browser, where you are already signed in. The tab it works in has a frame and a **Stop** button. The panel has
Plan, Manual and Auto modes; in Manual, where it starts, it asks before it clicks or types. You can also dictate or talk, once the voice is set up in
the app.

## Update / uninstall

- **Update:** run the install command again (npm: `npm update -g maxedcode`, then `maxedcode`). Your chats and
  settings stay.
- **Uninstall:** `maxed uninstall` (or `program\bin\uninstall.bat` in the install folder). It removes the program,
  its shortcuts, its PATH entry and the browser bridge, and keeps `configs\` and your chats in
  `%USERPROFILE%\.maxedcode`; `maxed uninstall --purge` removes those too.
- **Installed with npm:** `maxedcode uninstall` does the same and then removes the npm package. (`npm uninstall -g
  maxedcode` alone would leave the program behind: npm runs no uninstall scripts.)

## Run from source

```
git clone https://github.com/maxed4you/Maxedcode
cd Maxedcode
python agent\local_agent.py          # the CLI; asks for the model server on first start
cd ui; npm ci; npm run build; cd ..  # the app window's page (Angular; needs Node.js 24)
python agent\local_agent.py --app    # the app window (Electron is downloaded once on the first start)
python agent\run_all_tests.py        # the test suites
```
Working on the window's page: see [ui/README.md](ui/README.md) (`npm start` shows it in your browser and rebuilds it
on every change).

| folder | what's inside |
|---|---|
| `agent\` | the agent: `local_agent.py`, the `maxedcode\` package, `install.py` (setup wizard), `tests\` |
| `desktop\` | the app window: Electron (JavaScript), the same on Windows, macOS and Linux; Electron itself is downloaded once |
| `ui\` | the app window's page: Angular 22, built into `agent\maxedcode\webapp\ui` |
| `installer\` | the setup and `build.py`: a click on `build.cmd` (Windows) or `build.command` (macOS, Linux) puts everything into `build\`; pushing a `v*` tag does the same on GitHub |
| `bin\` | the npm entry point |

Contributions are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[Apache-2.0](LICENSE). The browser extension is based on [OpenSidekick](agent/maxedcode/chrome/extension/LICENSE-OpenSidekick.txt)
(MIT). The app window runs on [Electron](https://www.electronjs.org/) (MIT), downloaded from its official releases;
the packages built into the window's page are listed in `3rdpartylicenses.txt` next to it.
