// Browser tabs of the app's right panel. Each tab is a real browser view laid over the tab's area of the page:
// most sites refuse to be shown in an iframe, a view of its own opens any site.
//
// The page draws the address bar and tells where the tab's area is ({ browser: 'bounds', ... }); this file moves
// the view there and reports the tab's address, title and history back ({ browser: 'state', ... }).
'use strict'

const { WebContentsView, session } = require('electron')

// The tabs keep their own cookies and storage, apart from the app page and its access token.
const PARTITION = 'persist:browser-tabs'
const ALLOWED_PERMISSIONS = new Set(['fullscreen', 'clipboard-sanitized-write'])

const tabs = new Map()          // tab id -> { view, loading, error }
let mainWindow = null
let sendToPage = null

/** Called once when the main window exists. sendToPage(state) delivers a tab's state to the page. */
function attach(window, send) {
  mainWindow = window
  sendToPage = send
  // a site in a tab gets no camera, microphone, location ... (the agent's browser is not a place to grant them)
  session.fromPartition(PARTITION).setPermissionRequestHandler((contents, permission, allow) => {
    allow(ALLOWED_PERMISSIONS.has(permission))
  })
}

function isWebAddress(url) {
  return /^https?:\/\//i.test(url) || url === 'about:blank'
}

/** A message from the page: { browser: 'open' | 'bounds' | 'close' | 'back' | 'forward' | 'reload' | 'stop', id, ... } */
function handle(message) {
  if (!mainWindow || !message || typeof message !== 'object') return
  const id = String(message.id || '')
  if (message.browser === 'open') {
    openTab(id, String(message.url || ''))
    return
  }
  const tab = tabs.get(id)
  if (!tab) return
  const contents = tab.view.webContents
  const history = contents.navigationHistory
  if (message.browser === 'bounds') placeTab(tab, message)
  else if (message.browser === 'close') closeTab(id)
  else if (message.browser === 'back' && history.canGoBack()) history.goBack()
  else if (message.browser === 'forward' && history.canGoForward()) history.goForward()
  else if (message.browser === 'reload') contents.reload()
  else if (message.browser === 'stop') contents.stop()
}

function openTab(id, url) {
  if (!isWebAddress(url)) return
  const known = tabs.get(id)
  if (known) {
    known.view.webContents.loadURL(url).catch(() => {})       // a failure is reported by did-fail-load
    return
  }
  const view = new WebContentsView({ webPreferences: { partition: PARTITION, sandbox: true, contextIsolation: true } })
  view.setBackgroundColor('#ffffff')
  view.setVisible(false)                    // shown once the page tells where (placeTab)
  mainWindow.contentView.addChildView(view)
  const tab = { view, loading: false, error: null }
  tabs.set(id, tab)

  const contents = view.webContents
  contents.setWindowOpenHandler(({ url: target }) => {
    if (isWebAddress(target)) contents.loadURL(target).catch(() => {})    // a link to a new window: this tab
    return { action: 'deny' }
  })
  contents.on('did-start-loading', () => { tab.loading = true; tab.error = null; report(id) })
  contents.on('did-stop-loading', () => { tab.loading = false; report(id) })
  contents.on('did-fail-load', (event, code, description, failedUrl, isMainFrame) => {
    if (isMainFrame && code !== -3) tab.error = description      // -3: cancelled by another navigation
    report(id)
  })
  contents.on('did-navigate', () => report(id))
  contents.on('did-navigate-in-page', () => report(id))
  contents.on('page-title-updated', () => report(id))
  contents.loadURL(url).catch(() => {})
}

const TEXT_OF_PAGE = `String(getSelection()).trim() || (document.body ? document.body.innerText : '')`
const GRAB_TIMEOUT_MS = 5000

/**
 * What the chat gets of a tab: 'text' -> the selected text, else the page's own; 'picture' -> a PNG of what is seen.
 * null when there is nothing (no such tab, a page that does not answer).
 */
async function grab(id, what) {
  const tab = tabs.get(String(id || ''))
  if (!tab) return null
  const contents = tab.view.webContents
  const late = new Promise(resolve => setTimeout(() => resolve(null), GRAB_TIMEOUT_MS))
  try {
    if (what === 'text') {
      // a world of its own: the page's scripts can neither see nor change what is asked
      return await Promise.race([contents.executeJavaScriptInIsolatedWorld(999, [{ code: TEXT_OF_PAGE }]), late])
    }
    // the menu it was chosen from hid the tab: a hidden one has no picture
    for (let n = 0; n < 40 && !tab.view.getVisible(); n++) await new Promise(resolve => setTimeout(resolve, 50))
    await new Promise(resolve => setTimeout(resolve, 100))
    const image = await Promise.race([contents.capturePage(), late])
    return image && !image.isEmpty() ? image.toPNG() : null
  } catch (error) {
    return null
  }
}

/** Lays the tab over its area of the page, or hides it (another tab, a menu or dialog over it ...). */
function placeTab(tab, message) {
  if (!message.visible) {
    tab.view.setVisible(false)
    return
  }
  // the page measures in its own CSS pixels; the window's zoom scales them
  const zoom = mainWindow.webContents.getZoomFactor()
  tab.view.setBounds({
    x: Math.round(Number(message.x) * zoom),
    y: Math.round(Number(message.y) * zoom),
    width: Math.round(Number(message.w) * zoom),
    height: Math.round(Number(message.h) * zoom),
  })
  mainWindow.contentView.addChildView(tab.view)       // adding it again puts it on top
  tab.view.setVisible(true)
}

function closeTab(id) {
  const tab = tabs.get(id)
  if (!tab) return
  tabs.delete(id)
  if (mainWindow && !mainWindow.isDestroyed()) mainWindow.contentView.removeChildView(tab.view)
  tab.view.webContents.close()
}

/** The tab's address, title and history state for the page's address bar. */
function report(id) {
  const tab = tabs.get(id)
  if (!tab || !sendToPage) return
  const contents = tab.view.webContents
  sendToPage({
    browser: 'state',
    id,
    url: contents.getURL(),
    title: contents.getTitle(),
    back: contents.navigationHistory.canGoBack(),
    forward: contents.navigationHistory.canGoForward(),
    loading: tab.loading,
    error: tab.error,
  })
}

module.exports = { attach, handle, grab }
