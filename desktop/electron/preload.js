// What the maxedcode page may ask of its desktop window (main.js answers). The page sees this as
// window.maxedcodeDesktop; in a plain browser tab it does not exist and the page does without.
'use strict'

const { contextBridge, ipcRenderer, webUtils } = require('electron')

contextBridge.exposeInMainWorld('maxedcodeDesktop', {
  /** The system "choose a folder" dialog -> a path or null. */
  pickFolder: (start, title) => ipcRenderer.invoke('pick-folder', String(start || ''), String(title || '')),

  /** The system "open files" dialog, several files allowed -> [paths]. */
  pickFiles: start => ipcRenderer.invoke('pick-files', String(start || '')),

  /** The real paths of dropped files and folders (the page itself only sees their names), in the same order. */
  pathsOfFiles: files => Array.from(files || [], file => {
    try {
      return webUtils.getPathForFile(file)
    } catch (error) {
      return ''
    }
  }),

  /** A finished turn or a question while the window is not in front: a system notification. */
  notify: (title, text) => ipcRenderer.send('notify', String(title || ''), String(text || '')),

  /** The page's theme: the title bar and the window background follow it. preference: dark | light | system. */
  setTheme: (preference, isDark) => ipcRenderer.send('set-theme', String(preference || 'system'), Boolean(isDark)),

  /** Browser tabs of the right panel (see browser-tabs.js). */
  browserTab: message => ipcRenderer.send('browser-tab', message),
  /** The text ('text') or a PNG ('picture') of a browser tab, for the chat. */
  grabBrowserTab: (id, what) => ipcRenderer.invoke('browser-tab-grab', String(id || ''), String(what || '')),
  onBrowserTabState: callback => ipcRenderer.on('browser-tab-state', (event, state) => callback(state)),

  /** The window asks before it closes while a turn runs: the page's own dialog answers stop | background | cancel. */
  onCloseAsked: answer => ipcRenderer.on('ask-close', async (event, question) => {
    ipcRenderer.send('page-heard', question.id)
    let choice = 'cancel'
    try {
      choice = String(await answer(Number(question.running) || 0, String(question.model || '')))
    } finally {
      ipcRenderer.send('page-answer', question.id, choice)
    }
  }),
})
