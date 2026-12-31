// maxedcode app: the desktop window. One program for Windows, macOS and Linux, on x64 and ARM.
//
// The window shows maxedcode's own local web page (agent/maxedcode/webapp). All the agent's work is done by that
// Python server; the window only gives the page what a desktop app can: folder and file dialogs, real paths of
// dropped files, links in the system browser, notifications, the title bar color and real browser tabs.
//
// How it is started (agent/maxedcode/webapp/window.py does it for `maxed app`):
//   electron <this folder> --port=3077 --python=<python> --agent=<local_agent.py> --configs=<configs folder>
// Setup runs it once more on Windows to make the "maxedcode app" shortcuts:
//   electron <this folder> --create-shortcuts --python=<python> --agent=<local_agent.py>
'use strict'

const { app, BrowserWindow, Menu, Notification, dialog, ipcMain, nativeTheme, screen, shell } = require('electron')
const fs = require('fs')
const os = require('os')
const path = require('path')
const server = require('./server')
const browserTabs = require('./browser-tabs')
const { textsFor } = require('./texts')

const APP_ID = 'maxedcode.app'                                   // its own taskbar button and pin on Windows
// Windows: the id Electron registers for clicks on its notifications. Without a fixed one it makes a new registry
// entry every time its own Start menu shortcut is gone (removeElectronShortcut)
const TOAST_ID = '{E4111EFE-0168-4F42-AD36-E9C0AB9BD360}'
const HOME = path.join(os.homedir(), '.maxedcode-app')         // server logs, window size, the window's profile
const DESKTOP_DIR = path.dirname(__dirname)                      // desktop/: the icons
const ICON_PNG = path.join(DESKTOP_DIR, 'maxedcode.png')
const ICON = process.platform === 'win32' ? path.join(DESKTOP_DIR, 'maxedcode.ico') : ICON_PNG
const BOUNDS_FILE = path.join(HOME, 'window.json')
const DARK_BACKGROUND = '#000000'                                // --bg of the page (ui/src/styles.scss)
const LIGHT_BACKGROUND = '#ffffff'
const DEFAULT_PORT = 3077
const TITLE_BAR_HEIGHT = 48                                     // --bar of the page: the strip its buttons share with the window's

// ---------- command line ----------

function readOption(name) {
  const prefix = `--${name}=`
  const found = process.argv.find(arg => arg.startsWith(prefix))
  return found ? found.slice(prefix.length) : ''
}

/** local_agent.py near this folder: desktop/electron -> agent/ in the repository, program/ in an install. */
function findAgent() {
  let dir = __dirname
  for (let up = 0; up < 4; up++) {
    for (const candidate of [path.join(dir, 'local_agent.py'), path.join(dir, 'agent', 'local_agent.py')]) {
      if (fs.existsSync(candidate)) return candidate
    }
    dir = path.dirname(dir)
  }
  return ''
}

const options = {
  port: parseInt(readOption('port'), 10) || DEFAULT_PORT,
  python: readOption('python') || (process.platform === 'win32' ? 'python' : 'python3'),
  agent: readOption('agent') || findAgent(),
  configs: readOption('configs'),             // configs/ of the program (maxedcode/settings/configs.py): texts.csv is there
  createShortcuts: process.argv.includes('--create-shortcuts'),
}

/** On Windows, pythonw.exe next to python.exe starts maxedcode without a console window. */
function windowlessPython() {
  if (process.platform !== 'win32') return options.python
  const pythonw = path.join(path.dirname(options.python), 'pythonw.exe')
  return fs.existsSync(pythonw) ? pythonw : options.python
}

// ---------- state of the running window ----------

let mainWindow = null
let pageUrl = null              // the page address with its access token, once the server answers
let pageOrigin = null
let closeConfirmed = false      // the user agreed to close (or nothing was running)
let stopTurnsOnClose = false    // "stop it and close" was chosen
let modelOffOnClose = false     // "turn it off and close": the model started from here
const pageQuestions = new Map() // questions the page answers with its own dialog: id -> { heard, answer }
let questionCount = 0
const notifications = new Set() // kept until closed, or a click on one would be lost

// ---------- start ----------

// Each port has its own profile, so a test window on another port does not take over the main one.
app.setPath('userData', path.join(HOME, options.port === DEFAULT_PORT ? 'electron' : `electron-${options.port}`))

if (options.createShortcuts) {
  app.whenReady().then(() => app.exit(createShortcuts()))
} else if (!app.requestSingleInstanceLock()) {
  app.quit()                    // this window is open already: it comes to the front ('second-instance' below)
} else {
  if (process.platform === 'win32') {
    app.setAppUserModelId(APP_ID)
    app.setToastActivatorCLSID(TOAST_ID)
  }
  app.on('second-instance', bringWindowToFront)
  app.on('window-all-closed', onAllWindowsClosed)
  app.whenReady().then(openWindow)
}

async function openWindow() {
  removeElectronShortcut()
  copyOldWindowStorage()
  setMenu()
  if (process.platform === 'darwin' && app.dock) app.dock.setIcon(ICON_PNG)

  const saved = loadWindowBounds()
  mainWindow = new BrowserWindow({
    ...saved.bounds,
    minWidth: 480,
    minHeight: 360,
    title: 'maxedcode',
    icon: ICON,
    show: false,
    backgroundColor: DARK_BACKGROUND,
    ...titleBar(true),
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      sandbox: true,
      nodeIntegration: false,
      spellcheck: false,
    },
  })
  if (saved.maximized) mainWindow.maximize()
  if (process.platform === 'win32') {
    // a taskbar pin of the window starts maxedcode, not electron.exe
    mainWindow.setAppDetails({
      appId: APP_ID,
      appIconPath: ICON,
      relaunchCommand: `"${windowlessPython()}" "${options.agent}" --app`,
      relaunchDisplayName: 'maxedcode app',
    })
  }
  watchWindow(mainWindow)
  browserTabs.attach(mainWindow, state => sendToPage('browser-tab-state', state))
  mainWindow.once('ready-to-show', () => mainWindow.show())
  mainWindow.loadURL(startScreen(text('window.starting')))

  try {
    pageUrl = await server.ensureServer({ port: options.port, python: options.python, agent: options.agent, home: HOME })
  } catch (error) {
    // said in the window itself, where the page would be: no system message box
    const reason = error.textKey ? text(error.textKey, error.values) : error.message
    mainWindow.loadURL(startScreen(reason + '\n\n' + text('window.openAgain')))
    return
  }
  pageOrigin = new URL(pageUrl).origin
  allowPagePermissions(mainWindow.webContents.session)
  mainWindow.loadURL(pageUrl)
}

/**
 * Windows: no title bar of its own. The page goes up to the window's edge, and the system's three buttons lie over its
 * top right corner (the page keeps that place free: --bar-right in ui/src/styles.scss) and can be moved by its top
 * strip. macOS and Linux keep the title bar of their system.
 */
function titleBar(isDark) {
  if (process.platform !== 'win32') return {}
  return {
    titleBarStyle: 'hidden',
    titleBarOverlay: { color: '#00000000', symbolColor: isDark ? '#c8c8c8' : '#333333', height: TITLE_BAR_HEIGHT },
  }
}

/** Every event of the main window and its page in one place. */
function watchWindow(window) {
  const page = window.webContents
  // links that open a new window: the system browser
  page.setWindowOpenHandler(({ url }) => {
    openOutside(url)
    return { action: 'deny' }
  })
  // the window itself only ever shows maxedcode's page (a Browser tab of the panel is a view of its own)
  page.on('will-navigate', (event, url) => {
    if (isOwnPage(url)) return
    event.preventDefault()
    openOutside(url)
  })
  page.on('page-title-updated', (event, title) => {
    event.preventDefault()
    window.setTitle(!title || title.startsWith('http') ? 'maxedcode' : title)
  })
  page.on('render-process-gone', (event, details) => {
    if (details.reason !== 'clean-exit' && pageUrl) page.loadURL(pageUrl)
  })
  page.on('did-fail-load', (event, code, description, url, isMainFrame) => {
    if (isMainFrame && code !== -3 && pageUrl && url.startsWith(pageOrigin)) {
      page.loadURL(startScreen(text('window.noAnswer', { reason: description }) + '\n\n' + text('window.openAgain')))
    }
  })
  page.on('before-input-event', (event, input) => {
    if (handleShortcutKey(page, input)) event.preventDefault()
  })
  window.on('focus', () => window.flashFrame(false))
  window.on('close', onCloseRequested)
}

// ---------- the page's requests (preload.js) ----------

function fromOwnPage(event) {
  return Boolean(event.senderFrame && isOwnPage(event.senderFrame.url))
}

function sendToPage(channel, message) {
  if (mainWindow && !mainWindow.isDestroyed()) mainWindow.webContents.send(channel, message)
}

ipcMain.handle('pick-folder', async (event, start, title) => {
  if (!fromOwnPage(event)) return null
  const result = await dialog.showOpenDialog(mainWindow, {
    title: title || undefined,
    defaultPath: existingFolder(start),
    properties: ['openDirectory', 'createDirectory'],
  })
  return result.canceled ? null : result.filePaths[0] || null
})

ipcMain.handle('pick-files', async (event, start) => {
  if (!fromOwnPage(event)) return []
  const result = await dialog.showOpenDialog(mainWindow, {
    defaultPath: existingFolder(start),
    properties: ['openFile', 'multiSelections'],
  })
  return result.canceled ? [] : result.filePaths
})

ipcMain.on('notify', (event, title, text) => {
  if (fromOwnPage(event)) notify(title, text)
})

ipcMain.on('set-theme', (event, preference, isDark) => {
  if (!fromOwnPage(event) || !mainWindow) return
  // "system" keeps following the system theme, so the page's own "system" setting still sees its changes
  nativeTheme.themeSource = ['dark', 'light'].includes(preference) ? preference : 'system'
  mainWindow.setBackgroundColor(isDark ? DARK_BACKGROUND : LIGHT_BACKGROUND)
  if (process.platform === 'win32') mainWindow.setTitleBarOverlay(titleBar(isDark).titleBarOverlay)
})

ipcMain.on('browser-tab', (event, message) => {
  if (fromOwnPage(event)) browserTabs.handle(message)
})

ipcMain.handle('browser-tab-grab', (event, id, what) => (fromOwnPage(event) ? browserTabs.grab(id, what) : null))

// the page heard a question (askPage) and shows its dialog; later its answer
ipcMain.on('page-heard', (event, id) => {
  if (fromOwnPage(event)) pageQuestions.get(id)?.heard()
})
ipcMain.on('page-answer', (event, id, answer) => {
  if (!fromOwnPage(event)) return
  pageQuestions.get(id)?.answer(answer)
  pageQuestions.delete(id)
})

/**
 * A question the page asks with its own dialog (shared/modal in the Angular page) -> its answer, or null when the
 * page does not take it within `wait` ms (it is not loaded, or broken): then the caller asks the system way.
 */
function askPage(channel, message, wait = 3000) {
  return new Promise(resolve => {
    const id = ++questionCount
    const timer = setTimeout(() => {
      pageQuestions.delete(id)
      resolve(null)
    }, wait)
    pageQuestions.set(id, { heard: () => clearTimeout(timer), answer: resolve })
    sendToPage(channel, { id, ...message })
  })
}

// ---------- closing ----------

async function onCloseRequested(event) {
  if (closeConfirmed || !pageUrl) {
    saveWindowBounds()
    return
  }
  event.preventDefault()
  // A turn still running, or a model started from here: closing the window used to leave them unseen. Ask what to do.
  const { running, model } = await server.leftRunning(pageUrl)
  if (running > 0 || model) {
    // the page's own dialogs; the system's only when the page cannot answer
    const answer = await askPage('ask-close', { running, model }) || await askSystem(running, model)
    if (!CLOSE_ANSWERS.includes(answer)) return     // Cancel: the window stays open
    stopTurnsOnClose = answer.startsWith('stop')
    modelOffOnClose = answer.endsWith('model-off')
  }
  closeConfirmed = true
  mainWindow.close()
}

/** The answers that close the window (App.askToClose in the page gives the same). */
const CLOSE_ANSWERS = ['stop', 'background', 'close', 'stop+model-off', 'model-off']

/** The same questions as the page's, in the system's message boxes. An answer finished in the background needs the model. */
async function askSystem(running, model) {
  const ask = async (question, answers) => answers[(await dialog.showMessageBox(mainWindow, question)).response]
  const turns = running > 0 ? await ask(closeQuestion(running), ['stop', 'background', 'cancel']) : 'close'
  if (!model || turns === 'background' || turns === 'cancel') return turns
  const left = await ask(modelQuestion(model), ['off', 'stays', 'cancel'])
  if (left === 'cancel') return left
  if (left === 'stays') return turns
  return turns === 'stop' ? 'stop+model-off' : 'model-off'
}

function modelQuestion(model) {
  return {
    type: 'question',
    buttons: [text('window.modelOff'), text('window.modelStays'), text('window.cancel')],
    defaultId: 0,
    cancelId: 2,
    message: text('window.modelLeft'),
    detail: text('window.modelLeftDetail', { model }),
  }
}

function closeQuestion(running) {
  return {
    type: 'question',
    buttons: [text('window.stopAndClose'), text('window.letItFinish'), text('window.cancel')],
    defaultId: 0,
    cancelId: 2,
    message: text('window.stillWorking', { n: running }),
    detail: text('window.stillWorkingDetail'),
  }
}

/**
 * A text in the page's language (the one it last told the server, else English): configs/texts.csv, which an
 * installation writes, else the texts.csv the program brings (maxedcode/settings/configs.py texts_file).
 */
function text(key, values) {
  const lang = pageLanguage() || app.getLocale().slice(0, 2)      // a language without texts: English
  const system = { win32: 'win', darwin: 'mac' }[process.platform] || 'linux'
  const files = [path.join(path.dirname(options.agent), 'maxedcode', 'texts.csv')]
  if (options.configs) files.unshift(path.join(options.configs, 'texts.csv'))
  let csv = ''
  for (const file of files) {
    try {
      csv = fs.readFileSync(file, 'utf8')
      break
    } catch (error) {
      // not there: the next one; none at all: the key itself is shown
    }
  }
  return textsFor(csv, lang, system).get(key, values)
}

/** The screen shown while the server starts. */
function startScreen(message) {
  const escaped = message.replace(/[&<>]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' })[c])
  const page = '<!DOCTYPE html><meta charset="utf-8"><title>maxedcode</title>' +
    '<body style="margin:0;height:100vh;display:flex;align-items:center;justify-content:center;background:#000;-webkit-app-region:drag;' +
    'color:#a0a0a0;font:15px system-ui,-apple-system,Segoe UI,sans-serif;white-space:pre-line;text-align:center;padding:0 40px">' + escaped + '</body>'
  return 'data:text/html;charset=utf-8,' + encodeURIComponent(page)
}

/** The page's language as it last told the server (~/.maxedcode-app/lang.txt), else "". */
function pageLanguage() {
  try {
    return fs.readFileSync(path.join(HOME, 'lang.txt'), 'utf8').trim()
  } catch (error) {
    return ''
  }
}

async function onAllWindowsClosed() {
  if (pageUrl) await server.tellWindowClosed(pageUrl, stopTurnsOnClose, modelOffOnClose)
  for (const note of notifications) note.close()   // a click on one after the window is gone would start an empty Electron
  app.quit()
}

// ---------- small helpers ----------

function isOwnPage(url) {
  if (!pageOrigin || !url) return false
  return url === pageOrigin || url.startsWith(pageOrigin + '/') || url.startsWith('about:')
}

/** An outside address goes to the system browser (or mail program); nothing else is opened. */
function openOutside(url) {
  if (/^(https?:|mailto:)/i.test(url)) shell.openExternal(url).catch(() => {})
}

function existingFolder(folder) {
  try {
    if (folder && fs.statSync(folder).isDirectory()) return folder
  } catch (error) {
    // not there any more
  }
  return os.homedir()
}

function bringWindowToFront() {
  if (!mainWindow || mainWindow.isDestroyed()) return
  if (mainWindow.isMinimized()) mainWindow.restore()
  mainWindow.show()
  mainWindow.focus()
}

/** A finished turn or a question while the window is not in front. */
function notify(title, text) {
  if (!mainWindow || (mainWindow.isFocused() && !mainWindow.isMinimized())) return
  if (process.platform === 'darwin' && app.dock) app.dock.bounce('informational')
  else mainWindow.flashFrame(true)
  if (!Notification.isSupported()) return
  const note = new Notification({ title: title || 'maxedcode', body: text || '', icon: ICON_PNG })
  notifications.add(note)
  note.on('click', bringWindowToFront)
  note.on('close', () => notifications.delete(note))
  note.show()
  setTimeout(removeElectronShortcut, 3000)
}

/**
 * Windows: whenever Electron shows a notification it writes a Start menu shortcut of its own, "Electron.lnk", to its
 * bare program with our app id. Started from the Start menu that one opens an empty Electron, and it hides
 * "maxedcode app" there (one entry per app id). It is removed: a shortcut with our app id, to this program, without
 * arguments. "maxedcode app" starts Python and is never touched.
 */
function removeElectronShortcut() {
  if (process.platform !== 'win32') return
  const programs = path.join(app.getPath('appData'), 'Microsoft', 'Windows', 'Start Menu', 'Programs')
  let names = []
  try {
    names = fs.readdirSync(programs).filter((name) => name.toLowerCase().endsWith('.lnk'))
  } catch (error) {
    return
  }
  for (const name of names) {
    const link = path.join(programs, name)
    try {
      const details = shell.readShortcutLink(link)
      const toThisProgram = path.resolve(details.target || '').toLowerCase() === path.resolve(process.execPath).toLowerCase()
      if (details.appUserModelId === APP_ID && toThisProgram && !details.args) fs.unlinkSync(link)
    } catch (error) {
      // not a shortcut it can read: left alone
    }
  }
}

/**
 * The app page may use the clipboard; nothing else (camera, microphone, location ...) is ever granted.
 * Voice runs in its own Python process, not in the page.
 */
function allowPagePermissions(pageSession) {
  const allowed = new Set(['clipboard-read', 'clipboard-sanitized-write', 'fullscreen'])
  pageSession.setPermissionRequestHandler((contents, permission, allow, details) => {
    allow(allowed.has(permission) && isOwnPage(details.requestingUrl))
  })
}

/** The application menu: macOS needs one for copy / paste / quit; Windows and Linux show none. */
function setMenu() {
  if (process.platform !== 'darwin') {
    Menu.setApplicationMenu(null)
    return
  }
  Menu.setApplicationMenu(Menu.buildFromTemplate([
    { role: 'appMenu' }, { role: 'editMenu' }, { role: 'viewMenu' }, { role: 'windowMenu' },
  ]))
}

/**
 * Windows and Linux have no menu, so the usual keys are handled here: Ctrl + / - / 0 zoom the page,
 * F12 or Ctrl+Shift+I opens the developer tools. -> true when the key was used.
 */
function handleShortcutKey(page, input) {
  if (process.platform === 'darwin' || input.type !== 'keyDown') return false
  if (input.key === 'F12' || (input.control && input.shift && input.key.toLowerCase() === 'i')) {
    page.toggleDevTools()
    return true
  }
  if (!input.control || input.alt) return false
  const zoom = page.getZoomLevel()
  if (input.key === '=' || input.key === '+') page.setZoomLevel(Math.min(zoom + 0.5, 5))
  else if (input.key === '-') page.setZoomLevel(Math.max(zoom - 0.5, -5))
  else if (input.key === '0') page.setZoomLevel(0)
  else return false
  return true
}

// ---------- window size and position ----------

/** The last size and place, when it is still on a screen; else 80% of the screen, centered. */
function loadWindowBounds() {
  const area = screen.getPrimaryDisplay().workAreaSize
  const fallback = {
    bounds: { width: Math.min(Math.round(area.width * 0.8), 1800), height: Math.min(Math.round(area.height * 0.85), 1150) },
    maximized: false,
  }
  try {
    const saved = JSON.parse(fs.readFileSync(BOUNDS_FILE, 'utf8'))
    const bounds = { x: saved.x, y: saved.y, width: saved.width, height: saved.height }
    if (!Object.values(bounds).every(Number.isFinite)) return fallback
    const onScreen = screen.getAllDisplays().some(display => overlaps(display.workArea, bounds))
    return onScreen ? { bounds, maximized: Boolean(saved.maximized) } : fallback
  } catch (error) {
    return fallback
  }
}

function overlaps(a, b) {
  return a.x < b.x + b.width && b.x < a.x + a.width && a.y < b.y + b.height && b.y < a.y + a.height
}

function saveWindowBounds() {
  if (!mainWindow || mainWindow.isDestroyed()) return
  try {
    fs.mkdirSync(HOME, { recursive: true })
    fs.writeFileSync(BOUNDS_FILE, JSON.stringify({ ...mainWindow.getNormalBounds(), maximized: mainWindow.isMaximized() }))
  } catch (error) {
    // the size is only a convenience
  }
}

// ---------- once: things the older windows left ----------

/**
 * The page keeps its chat folders and project names in localStorage. The older Windows window (WebView2) kept them
 * in ~/.maxedcode-app/webview2: on the first start they are copied into this window's own profile.
 */
function copyOldWindowStorage() {
  const target = path.join(app.getPath('userData'), 'Local Storage')
  const source = [
    path.join(HOME, 'webview2', 'EBWebView', 'Default', 'Local Storage'),     // Windows
    path.join(HOME, 'webview', 'Local Storage'),                              // Linux: pywebview with Qt
  ].find(folder => fs.existsSync(folder))
  if (fs.existsSync(target) || !source) return
  const part = target + '.part'
  try {
    // LOCK is held by an old window that is still open, and means nothing in a copy
    fs.rmSync(part, { recursive: true, force: true })
    fs.cpSync(source, part, { recursive: true, filter: file => path.basename(file) !== 'LOCK' })
    fs.renameSync(part, target)
  } catch (error) {
    // the page starts with an empty list of folders; the chats themselves are the server's
  }
}

/** "maxedcode app" on the desktop and in the Start menu (Windows; setup asks for them). -> exit code. */
function createShortcuts() {
  if (process.platform !== 'win32') return 0
  const startMenu = path.join(app.getPath('appData'), 'Microsoft', 'Windows', 'Start Menu', 'Programs')
  let failed = 0
  for (const folder of [app.getPath('desktop'), startMenu]) {
    const link = path.join(folder, 'maxedcode app.lnk')
    const made = shell.writeShortcutLink(link, 'create', {
      target: windowlessPython(),
      args: `"${options.agent}" --app`,
      cwd: path.dirname(options.agent),
      icon: ICON,
      iconIndex: 0,
      appUserModelId: APP_ID,          // notifications and the taskbar pin belong to this shortcut
      description: 'maxedcode in its own window',
    })
    console.log(made ? `Shortcut: ${link}` : `Shortcut not created: ${link}`)
    if (!made) failed++
  }
  return failed ? 1 : 0
}
