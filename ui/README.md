# maxedcode window page (Angular)

The page of the app window: Angular 22, standalone components, signals, SCSS. The Electron window
(`desktop/electron`) shows it; the Python server (`agent/maxedcode/webapp/server.py`) serves it and answers its
`/api/...` requests. Every text of the page is a key of `agent/maxedcode/texts.csv`, shown with the `language` pipe.

## Build

```
npm ci
npm run build        # -> agent/maxedcode/webapp/ui (the server serves it from there)
npm test             # unit tests (Vitest); npx ng test --watch=false runs them once
npm run lint         # angular-eslint; a promise nobody waits for is written `void this.load();`
```

## Work on it in a browser

`npm start` shows the page at http://localhost:4200 and rebuilds it on every change. Its `/api` requests go to a
maxedcode server through `proxy.conf.mjs`, which adds the server's access cookie. Start that server first, with a
token of your own and, so your own chats stay untouched, a home folder of its own (`.dev/` is git-ignored):

```
cd agent
MAXEDCODE_APP_TOKEN=dev AGENT_HOME=../.dev/home python local_agent.py --app --serve --port 3177
cd ../ui
npm start            # MAXEDCODE_APP_TOKEN and MAXEDCODE_PORT, if not dev / 3177
```

In PowerShell set the variables first: `$env:MAXEDCODE_APP_TOKEN = 'dev'; $env:AGENT_HOME = '..\.dev\home'`.

## Where things are

One folder per domain, the component's `.ts`, `.html` and `.scss` side by side. Exported interfaces live in the
domain's `interfaces/`, exported constants in its `constants/`, exported helper functions in files of their own.

- `chat/` — the open chat: `session/` (chats, turns, queue), `answer/` (an answer and its steps), `message/`,
  `markdown/`, `composer/` (the input), `commands/` ("/" commands), `side-questions/` (/btw), `view/`
- `sidebar/`, `projects/`, `chats/` — the left column and what it lists
- `language/` — the `language` pipe and the texts of texts.csv
- `server/` — every request to the Python server
- `panel/` — the right panel: files, file preview, terminal (xterm.js), browser, the chat's changes
- `settings/` — the settings page: its map, its search and its sections; `agent-settings/`, `cli/`, `cloud/`, `launch/` (Start models),
  `voice/`, `update/`, `setup/` (the first start) — what those sections show and change
- `desktop/` — what the Electron window adds (dialogs, dropped files' paths, browser tabs); nothing in a browser tab
- `layout/`, `appearance/`, `window-memory/`, `window-settings/`, `notifications/` — the window as a whole
- `shared/` — pieces used everywhere: icons, menus, toasts, the lightbox, the logo, buttons, the resize handle
- `src/styles/` — SCSS mixins shared by components (`@use 'controls'`: buttons, fields, tags; `'motion'`, `'menu'`,
  `'settings'` ...). `styles.scss` keeps only the theme's colours, resets and `.muted` / `.small` / `.grow`.
- `src/testing/` — what every unit test gets (a fake server, the test DOM's missing pieces, `settled()`)

New parts are made with the Angular CLI (`npx ng g c <domain>/<name>`: a folder with the component's `.ts`, `.html`,
`.scss` and test), then filled in.
