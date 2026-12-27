# Porting the window page to Angular

The old page is `agent/maxedcode/webapp/static/` (app.js, app.css, index.html, vt.js, voice.js). Each part moves
into a domain folder of `ui/src/app/`; when everything below is ticked, `static/` is deleted and the server keeps
serving only the Angular build (`agent/maxedcode/webapp/ui`). This file goes with it.

Every text goes through the `language` pipe (templates) or `Language.text()` (code); new texts go into
`agent/maxedcode/texts.csv`. No Russian or English sentence lives in a `.ts` or `.html` file.

How the code is laid out (angular.dev's style guide, plus these rules of this project):
- folders by domain (feature), never by type; a component's `.ts`, `.html` and `.scss` side by side
- markup only in `.html` templates (no HTML or SVG built as text); styles only in `.scss` files
- shared looks are SCSS mixins in `ui/src/styles` (`@use 'controls'`, `@use 'motion'`), not global classes
- a file with a class exports only that class; exported interfaces go to the domain's `interfaces/`, exported
  constants to its `constants/`, exported functions to files of their own

## Foundation
- [x] server/ServerApi: JSON GET/POST, NDJSON streams
- [x] language/Language + `language` pipe (GET /api/texts)
- [x] window-settings/WindowSettings (app-config.json)
- [x] desktop/Desktop (window.maxedcodeDesktop)
- [x] window-memory/WindowMemory (localStorage: drafts, panel tabs, unseen, widths)
- [x] appearance: theme, font size, Ctrl +/-
- [x] app shell: sidebar, rail mode, sidebar resizer, connection lost box
- [ ] app shell: main and panel, the other keyboard shortcuts, quote button
- [x] shared: icon, menu (+ keyboard, submenu, search), toast, inline rename, resize handle, clipboard
- [ ] shared: row, pick, toggle, modal (with the settings)

## Sidebar (app.js 1425-1760)
- [x] projects: known folders, labels for same names, aliases, hide, open folder, copy path
- [x] project folders (groups) of chats, move chat, drag a chat onto a group
- [x] chats: running spinner, unseen dot, rename, archive, delete (confirm), "More N", "All folders"
- [x] search: filter by title, full-text hits with snippets (GET /api/search)
- [x] sort menu (recent / name / show archived), new project, open project
- [ ] update button (auto-update)

## Chat (app.js 616-1420, 1761-2690, 2960-3120, 5477-5843)
- [x] markdown + code highlighting (a tree drawn by templates)
- [ ] answer: work list (reasoning, tool steps, diffs, todo), collapsible, timing, usage
- [ ] turns: send, stream (POST /api/turn), watch (GET /api/watch), stop, steer, btw, queue
- [ ] approvals (Manual / Accept edits)
- [ ] composer: autosize, seats (mode, model + effort), slash and @ menus, attachments, drop, paste, quote
- [ ] changes card + notes to the agent
- [ ] lightbox, trace view, to-bottom button, scroll following
- [ ] title row: chat folder menu, open in app, more menu (rename, archive, fork, export)

## Right panel (app.js 3123-3867, vt.js)
- [ ] tabs, start page, resize, saved tabs
- [ ] files tree, file preview (text, image, binary), file actions
- [ ] terminal (vt.js -> a component)
- [ ] browser tab (desktop window's real browser) and iframe fallback

## Settings (app.js 3868-5476)
- [ ] dialog with sections
- [ ] general (shared folder, permission mode, language, theme, font size, web search, update)
- [ ] chat (details, fold, replies, busy send, trace)
- [ ] connection, start models (launcher, engines), answers, cloud
- [ ] tools, MCP, hooks, permissions, memory
- [ ] browser extension
- [ ] voice (voice.js)
- [ ] first-start server picker

## Switch-over
- [ ] Python tests that read app.js moved to the Angular tests
- [ ] CI and release build the UI; installer copies it
- [ ] delete agent/maxedcode/webapp/static/
