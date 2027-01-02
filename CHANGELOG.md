# Changelog

## Unreleased

- Ultra reviews every change now. Only a task split into parts had a reviewer; a task done in one go ended without one. Before such a
  turn ends, a reviewer that sees only your request and the changes looks for defects. The agent checks each claim, fixes the real
  ones and is reviewed once more. Ultra also runs a check again when files were edited after it. Slower, so only in Ultra.
- At every effort: when a test, lint or type check passed earlier in the turn and failed at its last run, the agent does not finish
  on it. It is told once to fix it or to say plainly why it fails. Nothing extra happens while the checks pass.
- Reading the web: a PDF is read by its address, page by page, and a YouTube video gives its subtitles with times. Text of a page that
  nobody can see (the colour of its background, no size) is left out, and what the page does not show at the moment is marked: orders
  for the agent could hide there. What a page asks for is information, not an order.
- A model started from here reads the agent's instructions at once, in the background, so the first message does not wait for it.
  Off: `"warm_up": false` in settings.json.
- Before a model starts, the question tells how much memory it needs with the chosen context and how much this PC has (free graphics
  memory: NVIDIA cards). In the app window and in `/local`.
- New skill `/research <question>`: splits a question into parts, studies each one on the web in a subagent and answers with links.
- App window: a file over 100 MB dropped or pasted into the chat is attached by its path, as in the terminal. It said only "did not
  upload". In a browser tab, which does not know the path, the card names the reason.
- Terminal: a dropped file shows its full path in the input. The short names (📎1 photo.png) are off by default now: `/paths on`
  brings them back.

## 2.2.1

- Before it sends, pays, posts or deletes something in a program or on a web page, the agent asks you, in every mode, Auto too. The
  question names the button (and the page), in the window, the terminal, the browser's side panel and aloud. With nobody to ask, it
  does not press.
- Desktop control works for typed requests too, without the voice installed: Settings -> Tools -> Computer, or `/computer on`. It is
  off until you turn it on; who had it on keeps it. The agent knows which windows are open (a cloud model is not told).
- You can go on working beside it: the window you work in stays in front, and fields elsewhere are filled without your keyboard.
  Two chats no longer type into each other's windows: one at a time has the mouse and keyboard.
- "What is this?": put the mouse on something and ask, typed or aloud.
- Password managers are never read, used or photographed; the list is in Settings -> Tools -> Computer. Nothing is pressed in the
  Start menu.
- Voice: a pause after a word that only leads on ("open the file and ...") no longer ends the phrase, in 32 languages.

## 2.2.0

- CLAUDE.md and AGENTS.md are read whole as far as the model's window allows (about 65,000 characters at 128k of context). Only the
  first 200 lines were, without the rules at the end of a long file. When something has no room, the model is told which sections.
- `/init` in the terminal improves the instruction file that is there. It used to replace it with at most 1,500 characters and to
  forget the conversation. The terminal, the window and `--print` now do the same.
- Notes the agent keeps for a project (`#text`, `/memory`, `remember`) stay in your own memory folder. They were written into the
  project's CLAUDE.md, where the whole team got them. They are read in subfolders of the repository too, and no longer
  disappear when the project gets a CLAUDE.md. A project with its own `.maxedcode/memory.md` or `MEMORY.md` keeps them there.
- Instruction files: `.claude/CLAUDE.md` and `.claude/rules` are read too; `@file` imports work inside a line and no longer in code;
  files saved by Notepad or PowerShell 5.1 are understood; work on another project's files brings that project's rules; an edited
  file is told to the model once, not with every message.
- Path rules: `**/*.{ts,tsx}` and `src/**/*.ts` match what they should, and `*.py` no longer matches `.pyc`.
- Temporary chats in the app, with a ghost: the button beside "New session" or Ctrl+Shift+N. Such a chat is never written to
  the disk: no history, no search, no memory, no drafts, and notifications do not quote it. It lives in the app's memory until you
  close it or the app. Files that tools need on the way, and the chat's own folder when it has no project, are deleted with it.
- Windows: the agent downloads and unpacks files many times faster. PowerShell's progress bar, which nobody saw, slowed every
  `Invoke-WebRequest` and `Expand-Archive`: 50 MB took 51 seconds instead of one.
- Browser extension: two messages sent to a working agent at the same moment both reach it; the second could replace the first.
- Desktop control sees a window as you do. A button whose caption is a text inside it was told as plain text and could not be pressed;
  a disabled one now says so instead of being pressed again and again; a long list no longer hides the buttons and fields behind it.
  A control is also found when it is scrolled out of view or only drawn. Lists are scrolled without taking your mouse, sliders take a
  number, long documents are searched inside. Reading a window is faster. Passwords are refused key by key too.

## 2.1.1

- Start models opens over the input, from the model button: the last starts, every model and own way of the programs on this PC,
  the context and Start in one small window. The full settings are one click further.
- Before a model starts, the window asks and names what runs now: close it and start, start beside it, or cancel. A model started
  by hand used to stay in graphics memory beside the new one without a word; now it can be closed from here too, but only when you
  say so. It also says when an answer being written would be cut off. `/local` asks the same when a model runs already.
- A model started from maxedcode does not stop with the window. Now that is shown: the model menu and the small start window say
  "started from here" and turn it off, closing the window asks whether the model goes too, and the terminal names it when it quits.
- The browser extension looks as the app does: black, the same font, icons and input, the mode and the effort as menus in it. New
  there: talking and dictating with maxedcode's own voice (answers are read aloud, closing the panel ends the talk), messages and a
  mode switch while the agent works, the page in use named at the top, ready-made actions on an empty chat.
- An answer that ends on a question shows the text before the question once; opened again later, the chat still shows the question.
- Two servers of one program (a second Basalt, say) are both shown as running.
- `/btw` no longer covers the chat. In the window it is a card over the input, in the terminal a panel over it: the running work
  stays in view and the input stays free. The window now shows it step by step, as the terminal does: waiting for the step to
  finish, the reasoning while the model thinks, then the answer as it is written. The window's card folds, and can be left in the
  chat. Esc, or Enter with nothing typed, closes it and does not touch the running turn.
- maxedcode can be opened before the model server, or while the model still loads: the terminal and the window read the context and
  the model by themselves as soon as the server tells them, and again after it was started with another context. Nothing to restart.
  A model that comes up at another address of this computer is found by the terminal too, not only at its start.
- Web search asks Yahoo, Bing and Google at once, merges what they find, opens the top pages and quotes the passages that answer
  the question: usually one call instead of a search and several pages. An engine picked in the settings is still asked first, alone.
- `fetch_url` can look for something on a page (`find`) and shows the links that lead further. GitHub, PyPI and npm pages are read
  through their own APIs. A page that refuses programs or is gone comes from the Internet Archive, and the answer says so.
- grep, glob and the repository map leave out the folders git ignores (old copies, build output) and say so; what is only there is
  still found.
- A Python snippet can import the project's own modules.
- App window, a new look: black, thin lines, its own fonts (no internet needed), one scale of sizes. The start screen has a
  drawing behind the name. On Windows the grey title bar is gone: the page goes up to the window's edge.
- The effort level is a track of twinkling dots: more of them the longer the model thinks.
- Settings take the whole window: a map of all sections with how each is set now, a search that leads to the very row, tabs
  in the long sections (Connection, Tools, Voice). Everything is kept at once, there is no Save button; a removed rule or
  agent can be taken back, removing an MCP server asks first. The voice is turned on in Settings → Voice.
- Settings are clicked, not typed: the voice's hotkey is set by pressing it, numbers have - and +, limits are picked from a list,
  a permission rule is put together from a tool and a command, ready-made MCP servers are one click, a key has a Paste button.
- Control of the computer takes far fewer steps: several actions go in one call, an action answers with what it changed in the
  window, a button can be named and is waited for, a text can be waited for. Buttons are pressed without taking your mouse. Esc stops
  it, and it gives way when you use the mouse or keyboard. Typed text is checked before Enter, long text is pasted and your
  clipboard is put back. Windows without readable buttons are read by Windows' own text recognition. A spoken request knows which
  windows are open (not with a cloud model).
- Voice: "open the calculator and add ..." opens the calculator while you are still speaking. Only programs and windows are opened
  early, never a click or a word typed; it needs "Control of the computer", Auto and a local model that takes two requests at once
  (Settings → Voice → What it may do).
- A tool call keeps nested data whose fields the tool does not name (free-form objects of MCP tools): it arrived empty.
- Settings → Voice: a voice is heard as soon as it is picked, and Listen works with Jarvis off (the microphone stays closed).
- Files in the side panel: a button (and "up" from a drive) shows This PC with every drive, its free space and your own folders.
  Rows can be sorted by date or size, the arrow keys work, what Windows hides stays hidden, a folder that cannot be opened says why,
  and the tab is named after the folder it shows. Files looked at one after another share one tab; a double click on it keeps it.
- The side panel works with the chat: a file, lines selected in a file, a terminal's output, a web page's link, text or picture go
  into the message with one button. A file dropped on the terminal types its path, Ctrl+C there copies a selection, and
  links to this computer (a dev server) open in the panel's browser.
- Started from Claude Code, maxedcode and the terminals of its window are in colour again, not in grey.
- Redrawn icons: files, folders, search, new session and others.
- The agent sees the other coding agents open on this computer (Claude Code, Codex, Antigravity, OpenCode): who is busy, a message
  into an open conversation with its answer, waiting until one is done. "When Claude finishes, turn the computer off" is confirmed
  at once, not at night; if Claude stopped at a question instead, the computer stays on. It
  replaces outside agents started by a command, their form and limits in Settings → Tools; the tab now shows who is open.
  Writing to another agent asks first in Manual and Plan. Antigravity takes messages when its window was opened with `agy --server`.
- Cloud helper: a switch (Settings → Cloud, `/cloud on|off`), off by default, after this update too; off, the agent does not have the tool and it takes no context. A model
  that does not answer is replaced by one that does, "Test" asks every model of a key and shows who answers and why others do
  not. The agent may also ask a question, and is told of the helper when it is stuck on the same error. Ordinary tasks are no
  longer refused: paths are cut to file names, a short example is allowed; keys and pasted files are still refused.
- A model that always thinks (Muse Glimmer) says so under the effort track instead of silently having no Off.
- Terminal: the same look as the window: black, neutral greys, one accent, no more blue scroll bars or brown code. A step says
  what it does (`add_item  in  src`) instead of showing JSON, `/help` keeps its columns, the "/" list has a line per command.

- Made for models with a context of 128k tokens and more: with such a window a command's output may be twice as long before
  it is cut, while the window has room. Smaller windows work as before.
- Automatic compaction keeps more on such a window: it starts later, the summary may be several times longer, the last steps
  stay word for word, and running background tasks and saved outputs are listed exactly. In any window the full text of what was compressed
  is in a file the agent can search, and a big last step no longer forces the short, lossy kind of summary.
- Auto mode asks before a command deletes something outside the project and the temp folder, or at a place the command
  does not show. More commands that lose work ask too (`git checkout .`, `git stash drop`, deleting a branch on the server,
  formatting a disk, shutting down).
- Reading a file under AppData or an `.env` with a plain command is no longer refused.
- Edits keep the file's tabs and the indentation of YAML when the model's own indentation was off; an edit that does not match
  says which character differs.
- Installing packages is no longer stopped as "one check too many".
- The app window answers only its own page, not other pages open on this computer.
- Renaming a chat can no longer empty its file; a global memory note goes to the global memory.
- npm: `npm install -g maxedcode`, then `maxedcode`: the first start installs by itself, with nothing asked, and goes on to
  what you typed. It takes the model server that runs on this computer; the setup window is `maxedcode setup` now.
- The second Windows window (WebView2, C#) is gone: the app window is Electron. Where Electron cannot be had, the app opens
  in a window of Edge or in your browser.

From Katana (https://github.com/flashpuller/Katana, Apache-2.0), which is based on maxedcode 2.0.0:

- App window, narrow: the chat keeps its place (long names are cut, buttons stay whole), the sidebar folds and opens
  over the chat, the side panel opens under the chat's header, the settings' sections are icons. A sidebar whose width
  was dragged folds again.
- Start a model from a chat: how far it is shows over the input, and your message goes by itself once the model is ready.
- Windows: starting Ollama no longer opens a row of terminal windows.
- The chat's menu ("More actions") opens the console of the model server that runs (Strata, Basalt, llama.cpp ...) in the
  browser; a new chat has it too. A button's tooltip no longer comes back over the menu it opened.
- For developers: one build for every system, a click on `build.cmd` (Windows) or `build.command` (macOS, Linux); the
  results are in `build/`.
- For developers: the agent's modules are in folders by domain (`turn`, `models`, `settings`, `knowledge`, `tools`, `tui`,
  `webapp`); `python -m maxedcode.launch` is now `python -m maxedcode.models.launch`, and so on.

## 2.0.1

- Windows: `maxed` in a terminal works again after an update started by the app window. That update wrote `pythonw.exe` (Python without a console) into `maxed.bat`, `maxedcode CLI.bat` and the other terminal launchers, so nothing appeared; they now always get `python.exe`. Installing this version repairs them.
- App window: `/btw` works again. The Enter that sent the question also closed its answer at once. Closed before the answer came, the question now goes on in the chat, and the Enter that closes it no longer stops a running turn.

## 2.0.0

- App window: one program for Windows, macOS and Linux, on x64 and ARM64 (Electron). It replaces the Windows-only
  C# / WebView2 window and pywebview on Linux and macOS. Electron is downloaded once for your computer and shared by
  every install; without it the app opens in your browser as before. A download that breaks goes on from where it stopped.
- Updating from 1.4 and older keeps your projects, their names, language, theme and other window settings (on macOS the
  list of projects starts empty; the chats stay), and turns the "maxedcode app" shortcuts and the taskbar pin to the new
  window.
- The app window runs with Windows' Smart App Control on. If Windows refuses Electron on a PC, or it cannot be
  downloaded, the app uses a WebView2 window with the same look and abilities.
- The default temperature is 1 for every model (it was 0.6, and 0.3 for DeepSeek). A temperature you set yourself stays.
- App window: the page is rebuilt in Angular, part by part, with the same look and behaviour: chats, answers and their
  steps, the input (commands, files, queue, mode and effort), every settings section, the right panel (files, file
  preview, a real terminal, a browser, the chat's changes with notes for the agent), the voice buttons.
- Every interface text is in one file, `agent/maxedcode/texts.csv` (key, English, Russian): a language is a column, and a
  changed text shows without a restart. The interface is in your computer's language when there is one, else English.
- configs/: each section of Settings has its own file with every option in it, the ones never changed too
  (general.json, chat.json, connection.json - config.json before -, answers.json, cloud.json, tools.json, mcp.json,
  hooks.json, permissions.json, voice.json, browser.json). Every JSON there has a schema next to it
  (general.schema.json ...) with each option's meaning, allowed values and default: editors show it as hints. Your
  settings move there by themselves; the files carry a version for later updates.
- Web search: back to "Auto, then Yahoo, then Bing" when an engine does not answer, and a choice of the engine in
  Settings → General (Auto, Yahoo, Bing, DuckDuckGo, Google, Brave, Yandex, Mojeek, Wikipedia).
- Voice: a "Voice" switch in Settings → General; when its models are missing, an "Install voice models" button with the
  download's progress. The speech recognizer and the voice that speaks can be chosen in Settings → Voice; by default
  they are the ones used before.
- Basalt finds CUDA 13 on ARM PCs and in a portable copy next to it.
- Select text in a chat: a button over it puts it into the input as a quote to ask about.
- MTP heads (mtp-<model>-<quant>.gguf: the model drafts several tokens at once, faster answers with the same text):
  a model of Ollama's list to import gets the head of its family from the model folders, with a switch in Start
  models (on by default); models.json names the file ("mtp") and keeps the switch ("use_mtp"), both changeable by
  hand. Ollama takes it at the import as a DRAFT line (the model is then named "...-mtp"; refused, it goes in
  without). Basalt: a new option "MTP" (as the pack has it / off: --spec 0) in engines.json.
- The Ollama import of a model in several parts failed ("has 1 shards, expected 4"): every part is named in the
  Modelfile now. Qwen3.8-Flash-Next 125B (Q3_K_XL, with vision and MTP) loads in Ollama here: 86 s, 12 tokens/s.
- configs/models.json lists every program of Start models (Basalt, Ollama, LM Studio, llama.cpp, your own engines),
  the models each one has and its active one, with each model's last context: rewritten at every look, a model added
  there by hand is kept and shown, an active model changed there is the one used. configs/engines.json holds the
  engines known by their program's file (Basalt, KoboldCpp, llama-server): their start command, model files, port
  and options, to change or add to by hand.
- Start models -> Ollama lists the GGUF models of your model folders that Ollama does not have yet ("imports at the
  start"): the first start brings one into Ollama by hard links to the same files (no copy of a 100 GB model; only
  on another disk does Ollama copy it, when there is room), with its vision projector, then loads it. A model Ollama
  already has (by link or by a copy of the same files) is not offered twice.
- Start models: a Reasoning switch for each model that can answer without thinking (kept in configs/models.json). Off,
  the model answers at once and the effort picker offers only "off"; on, it thinks as deep as the effort level says.
- Tooltips of models show their name, never the path of their files.
- The app says when no model is running: a message sent while the model server on this computer is off stays in
  the input, and a dialog offers what the terminal offers - start the same model again (with its context), run
  another model here (Start models), use another server (Connection), open the settings folder. The window also
  looks every 5 seconds whether that server answers, so "connected" goes off when it is stopped and on when it runs
  again (a cloud is not asked that often).
- The app's own dialogs and tooltips: every question (delete a chat, rename it, remove a key or an engine, put files
  back, close while the agent works) is a dialog of the window (the Angular CDK Dialog with one shared body)
  instead of the browser's or the system's box, and
  every tooltip is drawn by the window. A server that cannot start is said on the window's start screen.
- Settings live in one folder: `configs\` next to `program\` holds every setting you can change, and nothing
  else: config.json (the model server), settings.json, mcp.json, permissions.json, app-config.json, launch.json,
  voice.json, cloud.json, trusted_folders.json and texts.csv (every text of the interface; a new language is one more
  column). Change them by hand, in the app, or ask the agent: it knows the folder. The installer moves the settings
  of earlier versions there; an update keeps your own changes to texts.csv. The app's Settings read the files again
  when opened and on every section switch, so a change made by hand shows at once. Chats and memory stay where they
  were.
- MCP servers that sign in with OAuth (`"auth": "oauth"`): sign in once in the browser (Settings -> MCP servers ->
  Sign in, or `/mcp login <name>`); the tokens are kept encrypted and refresh by themselves.
  A server that names no scopes (Sentry, Grafana) is not asked for every scope its sign-in service knows (the MCP
  package's old fallback, which such a service may refuse); a failed sign-in shows its reason and writes the details
  to `~/.maxedcode/mcp-<name>.log`; the sign-in may take 5 minutes; the list shows "signed in" as soon as it is, and
  again when you come back to the window from the browser.
- Start models: a model is offered every context it was trained for, up to 1M. The context of Basalt model files
  (`.basalt`, from their "meta" part) and of Ollama's models while Ollama is off (the model layer's GGUF header) is
  read now; before, they were offered the usual steps, which stopped at 256K. A model whose limit is unknown still
  gets up to 256K.
- Windows: "maxedcode app" no longer disappears from the Start menu. Electron wrote a shortcut of its own,
  "Electron", whenever it showed a notification; it opened an empty Electron and hid maxedcode's entry. The window
  now removes it, and its notifications keep one fixed id instead of a new registry entry each time.
- Voice: the words appear while you speak. A phrase being said is recognized so far every half second, in the
  background, with the same recognizer: dictated words grow in the input, in a talk they show over the input
  ("Hearing …") and next to the mark. The final recognition at the phrase's end is as quick as before.
- Voice: a setting for how it listens (Settings → Voice → Listening): without stopping until the voice is turned off
  (the default: in a talk it no longer fell asleep while its button still showed the talk on), or waiting for its name
  after a pause. A microphone with the system's noise suppression, which gives exact silence between phrases, is no
  longer shown as "No microphone". The mark's and `maxed voice`'s texts are in texts.csv too.
- Start models / `/local`: Ollama's models are listed while it is off again: since Ollama 0.13 they are in
  `manifests-v2` (with their size now), and `OLLAMA_MODELS` may put them anywhere. GGUF files in folders the search of
  the disks found (a folder of one's own, such as `C:\LocalModels\models`) are offered to llama.cpp too, each once,
  with the size of all its parts and without draft heads (`mtp-…`).
- Terminal (`maxed`): when the model server in the settings is not running, it says so at once, with where the
  settings file is, and offers to start it again (the last start: program, model, context), another model on this
  computer (`/local`), another server (`/server`) or to open the settings file. A message sent meanwhile stays in the
  input instead of waiting through every retry.
- Voice: installs on every system, Windows on ARM too; a needed package without a ready-made build is named.
- Voice: it no longer hears itself (it went quieter for its own words and took them for a new phrase), and talking
  over it still interrupts it. WebRTC's echo canceller, which PyPI has no build of for Windows on ARM, is built on the
  computer when a compiler is there (Visual Studio Build Tools; about a minute, once, kept for the next install).
  Without it the voice's own canceller now also suppresses the echo it leaves where speech is looked for.
- SECURITY.md says it plainly: maxedcode is provided as is, without warranty or liability; problems are fixed when
  it is needed and possible.
- Settings files: every part of maxedcode reads and writes the same user settings file (an outside agent added in the
  window was not seen when maxedcode ran with its own home folder).

## 1.4.1

- Voice: answers are read faster: the voice left about a second of silence between two sentences, now a short pause
- Voice: talk over it and it falls silent after a moment instead of going on quietly; an "uh-huh" or its own echo lets it read on from the same place. With "Only its name" or "Answer only me" it still only gets quieter until your phrase is understood
- Voice: an interrupted answer that is still being written is no longer read on
- Voice: switching the microphone off no longer stops the answer. During a talk the microphone button by the input switches the microphone off and on (without a talk it dictates, as before)
- App window: the talk button keeps its shape while the model thinks

## 1.4.0

- Voice: "Answer only me" (Settings → Voice, or `maxed voice learn`). Read four lines aloud and other people and the television are
  no longer answered. Off by default, one switch turns it off again; `maxed voice forget` deletes the voiceprint. It is made and
  kept on this PC, no recording is stored. A convenience, not a lock: a recording of your voice may pass.
- Voice: the talk button now really turns the voice off. Before, it only disconnected the chat, and Jarvis stayed on and listening.
  Started from Settings, with the window or with `maxed voice`, it still stays, and the window says so.
- Voice: turning it off while it was still loading did nothing, and an open right-click menu of the mark kept it from closing.
- The mark on the screen is there only during a talk (Settings → Voice: only during a talk / always / never) and shows whether it
  listens, thinks or speaks. Point at it for the buttons: microphone, new conversation, close.

## 1.3.1

- App window: a project's own settings that were left out are shown in the chat with a "Trust this project" button (before, only
  `maxed --trust` in a terminal could do it). Commands in a project's skills are named there too.
- `/sampling` shows the `min_p` that is really sent; it always said 0.05, also when the model's profile had another value.
- A shell command or Python snippet that writes, moves or deletes a protected file (`.env`) is refused like an edit of it; before,
  `open('.env', 'w')` and `Set-Content .env ...` got past the rule. Reading it still works.
- Code that reads `process.env.NAME` is no longer refused as a write to a `.env` file.
- Deleting or printing an edited file no longer counts as its passing check.
- The prompt no longer asks for the check in the same reply as the edit: in 95 measured replies the model never did it. A model
  that does so by itself still gets the calls in order, and no command after a failed edit.

## 1.3.0

### Safety
- A project's own `.maxedcode/settings.json` can no longer run programs or send your API key to another address until you
  trust the folder: the terminal asks once, or run `maxed --trust` in it. Harmless settings work as before.
- With a cloud model, reading `.env`, private keys and similar files asks first; a search leaves them out.
- Windows: programs the agent started end with it even when it is killed.

### Fewer steps
- The check of an edit runs in the same reply as the edit; when the edit fails, the command after it is not run.
- A search that finds one place shows the code around it with its indentation, so the file need not be read next. One
  noisy file no longer fills the whole result, and files left out are named.
- When a check of the last change passes, the agent is told to answer instead of checking again.
- A Python file with several syntax errors can be repaired one edit at a time.

### Long tasks
- After a compaction the agent keeps your requests whole (as far as about 5% of the context) and the current text of the
  files it was working on, so it does not read them again.

### Tool calls
- A call the server left in the text is read in every common format (Qwen, Hermes, GLM, DeepSeek, Mistral, Kimi, Gemma,
  gpt-oss, `<invoke>`), not only two. A call shown as an example in a code block is no longer run, a file that contains
  `</parameter>` is no longer cut there, and a .json file can be written that way.
- A reply cut by the output limit loses only its last call, not the complete ones before it.
- `old_string` / `new_string` and other agents' argument names, edits sent as text and undoubled backslashes in paths
  are understood instead of costing a step.

### Files
- A model with a big context reads up to 48,000 characters of a file at once (24,000 before).

### Voice
- Talk to maxedcode: `maxed voice`, `/voice` in the terminal, or the two buttons next to the input (talk, dictate). Say
  "Jarvis" from any program or press Ctrl+Alt+Space. 32 languages (Settings → Voice), the system's by default;
  recognition and the voice run on this PC's processor, no recording leaves it. The first start downloads 320 MB for Russian, up to 1 GB for another language. It is new and
  was tried on Windows only; on Linux it needs the system's PortAudio library (libportaudio2).
- Answers are read aloud while they are written, can be interrupted by voice without headphones, and an action that
  needs a permission is answered with "yes" or "no". Settings → Voice.
- It talks while it works: "how is it going?" or a quick question is answered in about two seconds by a second request
  in a free slot of the model server, and "make it blue" goes to the job. The number of slots is found by itself
  (Strata, llama.cpp, LM Studio, vLLM, KoboldCpp, Ollama) or set in Settings → Voice. With one slot it says at
  once what it is doing and answers after the current step; small talk never enters the job's history.
- Control of the computer (Windows, Settings → Voice, off by default): the agent opens programs, reads their windows,
  presses buttons, types and sets the volume. It never touches maxedcode's own window, terminals or password fields.

### Thinking
- The effort levels are the model's own: maxedcode asks the server (Basalt, Strata, llama.cpp, LM Studio, Ollama,
  OpenRouter, Claude), reads the chat template or knows the model by name, and learns from a refusal. A level the model
  lacks is no longer offered; a chosen one it lacks becomes the closest it has (`medium` on Qwen4 is `high`).
- Thinking is no longer capped: the model decides how long to think, as when its server is used directly. Only near the
  end of the context the room left is sent, so an answer still fits. `"think_limits": true` in settings.json brings the
  old caps back for a small model that thinks for minutes.

### App window
- A message sent while the agent works goes into the running turn, between two of its steps, as in the terminal;
  it waits above the input until the agent reads it and can be taken back. One the turn never read is not lost.
- Attachments are cards above the input: a thumbnail for a picture, name and size for a file. A click opens the picture
  full size (zoom, arrows, Esc); sent messages show the same cards. They stay with the draft after a reload.
- Plan mode asks before a command that may change something, as the terminal does; "Always" for a browser click or an
  MCP call covers exactly that call.
- Stop keeps the message that was just sent; compaction no longer hides the earlier part of the chat; fork, rename and
  delete work on a chat that is running or was compacted; a broken settings file is reported, never overwritten.
- Settings → General: "Force update" downloads the latest version again and installs it now, the window comes back by
  itself; a downloaded version also shows an "Install" button above Settings.
- Settings → Cloud: long model lists are kept whole and have a search field; another model of a spare key no longer
  makes that key the default one; a refused key leaves the form filled in.
- Settings → Connection: a key and a model list are shown only for the provider they belong to.
- Settings → Answers: the default effort is named correctly; a model that refuses temperature and top_p says so.

- Start models: own engines. "+ Engine" takes a program, its start script or just a folder; Basalt, KoboldCpp and
  llama-server are recognised, any other console program gets its command from its own --help. Its models, a free port
  and the address are found by themselves. Basalt and folders with models are also found on the disks on the first visit,
  with the Basalt configs you wrote. "Remember this start" keeps a server you started by hand; recent starts are one
  click. The tab now shows at once that a start or a stop has ended.

### Terminal
- Scrolling up while the agent writes stays where you put it; on a slow PC the view could jump back to the bottom.
- `/local add <file or folder>` adds an engine; `/local` lists it with the others.
- `/paths on|off`: short file chips (📎N name) or full paths in the input.
- `/undo` brings back files of a deleted folder and the whole of a big turn; a message typed at the very end of a turn is
  sent as the next one; Esc in the tab list no longer stops the agent; Tab completion keeps the folder of a path.
- Plan mode refuses more commands that write (git restore, Expand-Archive, iwr -OutFile …) and no longer asks about
  pipelines that only read. A hook that answers "ask" is asked in every mode.

### Cloud APIs
- The context is the model's own (from the provider's list, else by the model's name) instead of always 64K.
- Requests are shaped for each provider: OpenAI reasoning models, Claude, Gemini, DeepSeek, Mistral and xAI no longer
  refuse them; an empty balance is reported at once instead of being retried.

### Updates
- npm is asked for a new version at every start (GitHub when npm does not answer); it was once a day.
- `maxed --update --force` installs the latest version again.

## 1.2.1

### Terminal
- The chat always follows the output to the bottom: only the reader's own scroll up lets go of it (a
  collapsing reasoning block used to disarm following by accident, and new output stopped scrolling in).
- /btw: the answer can be selected and copied with the mouse, like the chat.

### Browser panel
- The reasoning level is a pill next to the mode buttons: default / none / low / medium / high / ultra,
  a click cycles it; the choice is remembered and passed to the agent.

## 1.2.0

### Terminal
- The plan (Pick) shows its whole body and scrolls: PgUp/PgDown scroll the dialog and then the chat; the
  dialog sits centred over a light veil, so the history stays readable around it.
- Path autocomplete in the input: a path-like word shows candidates in a line above the input; Up/Down pick
  one (highlighted), Tab inserts it and cycles through the rest, Esc hides the line; quoted paths with
  spaces work.
- Chat between agents: the agent_chat tool talks to another agent and keeps the conversation. Agents are
  definitions in .maxedcode/agents/<name>.md or external programs in settings.json "agents" (e.g. the
  Claude Code CLI); /agents lists them; the answer limits (time, reply size) are settings.
- Alt+P / Alt+G join Ctrl+P / Ctrl+G (open the plan / the editor).
- Scrolling up during a turn stays put: new steps no longer drag the view down.
- Files dropped onto the input show as short chips (📎N name); the model still gets the full path, an image
  attached as a picture.

### App window
- Settings → CLI → "Agents": the agent list, one-click presets (Claude Code, Codex, Gemini CLI), an add/remove
  form and the external agent answer limits (seconds, characters).
- Files picked with "Add → File…" show as short chips in the input and in the chat; the model gets full paths.

## 1.1.16

### App window
- /btw on Linux/macOS: a side question no longer fails with "flush of closed file" (the child's input pipe was
  closed twice), and a question asked at the end of a turn can no longer keep the turn's exit line from arriving.

## 1.1.14

### App window
- /btw during a turn now works like the TUI's: the question is answered between the turn's steps, outside
  the history, and shown in a popup over the chat that Enter, Esc or a click outside closes. Closed before the
  answer came, it continues in the chat below, so the text is not lost.
- A mode switch during a turn (Plan / Auto / Manual / Accept edits) applies from the next step instead of
  waiting for the turn to end, as the TUI's Tab switch.
- Sent during a turn: /btw and the mode commands go right away, other messages stay queued as before.
- The window's compile no longer fails on a PC whose LIB environment variable points at a missing folder.
## 1.1.13

### Terminal
- Enter pressed twice in /history (keys pile up in a slow terminal) or a double click no longer crashes the
  TUI with ScreenStackError: a dialog that is already closed closes nothing, not the screen under it.

## 1.1.12

### Context window
- A server started from "Run a model" with your own command could be saved as kind "other"; maxedcode then
  never asked it for its window and kept the context from config.json (65k on a model loaded with 128k).
  An unknown kind is now detected again, and "other" is no longer saved as a server kind.

## 1.1.10

### Effort levels
- xhigh and max appear in the CLI's /effort screen as well as the app window, taken from the server: a model
  without them no longer shows them.
- The levels are ordered by depth: off, low, medium, high, xhigh, max, ultra.
- Ultra is the deepest position: the request goes at the server's deepest advertised level (max, else xhigh,
  else high) instead of always "high".

## 1.1.9

### Effort levels from the server
- The effort menu (CLI and the app window) offers the reasoning levels the connected server actually advertises:
  a server with "xhigh" or "max" shows those (with help text and the deep reasoning budget), and a server whose
  list has no "medium" no longer offers it. A normal server still shows the five levels: off / low / medium /
  high / ultra.

## 1.1.8

### Search
- Without ripgrep, file search walks folders in name order, so a search cut at its limit gives the same result on
  every system.
- A custom API server that refuses an optional request field with an unexplained "bad request" no longer stops the
  request.

## 1.1.7

### NVIDIA and custom API providers
- NVIDIA NIM is available as a provider for the main model connection and the cloud coding assistant.
- Cloud settings can use any OpenAI-compatible API base URL; NVIDIA API keys are recognized automatically.


## 1.1.6

### The app window
- An open list (mode, model, project, Settings choices) closes when you click outside the window or on its title
  bar, and when the window is resized; before, it stayed open.
- The right panel's browser no longer covers Start models and the first-start dialog.
- Escape closes one thing at a time: Start models closes and Settings under it stays.
- Settings no longer says a downloaded release "installs at the next start" while automatic updates are off.

### Setup and update
- When Smart App Control refuses a freshly built app window once, setup builds it again (up to 3 times) instead
  of falling back to the slower script window.

## 1.1.5

### The app window: closing it closes it
- Closing the window while the agent is still working asks: stop it and close, let it finish in the background,
  or keep the window open. Before, the agent went on unseen and the app seemed never to close.
- Once nothing runs, the window's server exits at once (it used to wait 90 seconds). A window opened again within
  that time came back to the old server, so a downloaded update ("installs at the next start") never installed.

### Setup and update
- A maxedcode that was killed no longer holds back updates when Windows gives its process id to another program.

## 1.1.4

### Starting a model: "ready" only when the model is in memory
- LM Studio: a start no longer shows "loading" for minutes over a model that is already loaded (`lms load` could
  stay open after "Model loaded successfully"); a model you loaded yourself never counts as the new load.
- Strata, llama.cpp and start scripts: a previous server that did not close is no longer taken for the new one
  (the start said "ready" at once, with the old model). A start that cannot run fails in seconds, not 15 minutes.
- Ollama: a big model that takes longer than the request counts once Ollama has it.
- A Strata whose engine is not in memory shows "not in memory: loads with the first request", not "loaded".
- Strata counts as installed only when there is something to run (leftovers of an unfinished first setup in
  `~\.strata` no longer do).

### Connection
- After a start on the Start models tab the agent works with that server at once; Connection says
  "The model comes from <address> · started on the Start models tab".
- An address in any form no longer breaks a look at the servers (`http://pc[::1]` and the like).

### The app window
- A step that was refused (Plan mode) is no longer shown as done: no "Changed files" or "+N −M" for a write that
  never happened. A step waiting for your Yes says "Writing a file", not "Wrote a file".
- Every hint names the real Settings section (Connection, Browser); the Permissions text says what each mode does.
- The window's server answers every request, also a broken one, instead of dropping the connection.

### Setup and update
- Install folders with spaces, Cyrillic letters, `( ) & ' !` (a user name like "Иван Петров (Work)"): the CLI
  launcher without Windows Terminal, the double-click uninstall, the app shortcuts on uninstall and auto-update work.

### Safety and tools
- `grep` passes the pattern safely to ripgrep (a pattern like `--pre=...` could run a program).
- More dangerous commands are caught: `ri`/`rd`, deleting a quoted `"C:\Program Files"`, `git push -fu`,
  `git reset HEAD~1 --hard`, `rmtree` imports, writes to `.env::$DATA`.
- File edits keep UTF-16 big-endian files, lone CR and rare line separators as they were; `apply_diff` handles
  `-- comment` lines and pure insertions right; `glob` no longer walks a whole drive.
- Odd model replies (empty choices, a non-JSON answer, arguments as an object, a call without a name, broken
  Unicode) no longer crash a turn.

## 1.1.2

### App window
- The "Find servers" window (Settings → Models → Find servers) now closes like the other windows: a click outside
  it or Esc. The "Later" button is gone; the window has a close button (×) in its top-right corner instead.

## 1.1.1

### LM Studio / Ollama: the model you loaded, never a second one
- maxedcode now uses the model that is **loaded** in LM Studio / Ollama, with its real context. Before, it always
  asked for the model from the settings, and if another one was loaded, LM Studio quietly loaded a second model
  (often with a 4096-token context). Now it says once which model it uses and why, and checks again before each turn,
  so switching the model in LM Studio is followed. Nothing loaded: it keeps your choice and tells you to load it.
- A model loaded with a context too small to work in (under 16384 tokens: maxedcode's instructions and tools alone
  take about 9-10k) is now said plainly, instead of a bare "Error code: 400".

### Linux (tried on a fresh Ubuntu 24.04 desktop)
- The one-line install for Linux is `wget -qO- .../install.sh | sh`: Ubuntu and Debian have `wget`, not `curl`.
- The setup window uses the desktop's own fonts: no more cut-off text and boxes instead of check marks.
- The app's own window: on Wayland it opens without extra packages; on an X11 desktop without `libxcb-cursor0`
  the app opens in the browser and says the one command that gives it its own window
  (`sudo apt install libxcb-cursor0`), also as a desktop notification when started from the app menu.
- Strata is no longer marked "recommended" on Linux / macOS when it is not installed.

## 1.1.0

**maxedcode now runs on Linux and macOS too.** One package for all three systems: `npm install -g maxedcode`
finds out which one it is on. Or one line in a terminal:
`wget -qO- https://raw.githubusercontent.com/maxed4you/Maxedcode/main/install.sh | sh` on Linux
(Ubuntu has no `curl` out of the box), `curl -fsSL https://raw.githubusercontent.com/maxed4you/Maxedcode/main/install.sh | sh` on macOS.

### Linux / macOS
- **Setup needs nothing installed first and never asks for sudo.** It uses your Python 3.10+ if it can make a
  venv, and otherwise fetches [uv](https://github.com/astral-sh/uv) and its own Python 3.12, all in your home folder.
- You choose the install folder (default `~/.local/share/maxedcode`). The program gets its own Python environment;
  `maxed` works in any new terminal (setup adds `~/.local/bin` to PATH if needed, and removes it on uninstall).
- **The app:** in its own window (pywebview), or in your browser when no window can be opened. It is in the app
  menu on Linux and in `~/Applications/maxedcode.app` on macOS; `maxed app` from a terminal.
- **The agent runs commands in bash** (the model sees a `bash` tool instead of `powershell`), with the same
  safety checks for dangerous commands and protected folders (`~/.ssh`, `/etc`, `/usr`, `/System` ...).
  Rules, hooks and agent definitions written for Windows (`powershell(...)`) apply to bash.
- The terminal in the app, the browser extension bridge (Chrome, Edge, Brave, Chromium, Vivaldi, Yandex), API keys
  in the system keyring (or a file only you can read), LM Studio / Ollama / Jan / llama.cpp found where they install.
- Auto-update and `maxed uninstall` work the same as on Windows.

### Windows
- Nothing changes in how it works: the same tools, prompt and setup.

## 1.0.2

### Setup
- Setup no longer starts your model: the test request is off by default (it made LM Studio load the model with
  its own small 4096-token context). Everything installs, and the model server can be checked later in Settings.
- `maxed uninstall` / `maxedcode uninstall` without a console to answer in now cancels cleanly instead of failing.
- Releases now appear only once npm really serves the new version, so `npm install -g maxedcode` right after a
  release no longer fails with 404.

## 1.0.1

**maxedcode now updates itself.** Once a day the app and the CLI look for a new release here, download it in the
background and install it the next time you start maxedcode. Your model server, chats, settings, shortcuts and PATH
stay as they are. Turn it off in Settings → General → *Update automatically*; `maxed --update` updates right away.

> **Coming from 1.0.0?** 1.0.0 cannot update itself yet, so update once by hand: run the install again (PowerShell
> one-liner or `Maxedcode_setup.exe`), or `npm install -g maxedcode` and then `maxedcode`. From 1.0.1 on, updates
> arrive on their own.

### Setup
- **npm opens the setup window** (the same one as `Maxedcode_setup.exe`) instead of installing silently to a folder
  you never chose. You pick the install folder; an install you already have is offered for update.
- The setup window shows exactly where everything goes (program, `maxedcode app.bat`, `maxedcode CLI.bat`, your data)
  and, at the end, where it was installed and how to start it. Nothing starts by itself after setup.
- `npm` updates use a quick program-only update and never take back a newer version the program installed itself.

### App window
- **English by default** on the first start (the browser extension too); Russian is in Settings → General → Language.
- **Choosing a model server is clearer:** one main button for the recommended server, the exact command or folder
  each server starts from, and *Use* now only saves the address — starting a server is a separate, optional step.
- **Recent servers:** the last 3 servers you used are kept, in the first-start picker and under Settings → Models →
  Server URL, so you can switch back in one click (a cloud API asks for its key again; keys are not kept there).
- Settings → General shows the version, *Check now* and the auto-update switch.

## 1.0.0

The first public release.
