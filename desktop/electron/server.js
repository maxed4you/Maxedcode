// The maxedcode web server (agent/maxedcode/webapp/server.py) that the window shows.
//
// The window reuses the server that already runs on its port (its address with the access token is kept in
// ~/.maxedcode-app/app-url-<port>.txt), or starts a new one in the background. When the window closes, the server
// is told so: it finishes a running turn first and then exits by itself.
'use strict'

const fs = require('fs')
const http = require('http')
const net = require('net')
const os = require('os')
const path = require('path')
const { spawn, spawnSync } = require('child_process')

const START_TIMEOUT_MS = 90 * 1000      // the first start after an update installs it first: give it time

let startedServer = null                // the server process this window started, or null

/** An error the window shows in the user's language: a key of maxedcode/texts.csv and its {values}. */
function failure(key, values) {
  const error = new Error(key)
  error.textKey = key
  error.values = values || {}
  return error
}

function sleep(ms) {
  return new Promise(resolve => setTimeout(resolve, ms))
}

function readText(file) {
  try {
    return fs.readFileSync(file, 'utf8')
  } catch (error) {
    return ''
  }
}

/** True when something answers on 127.0.0.1:port. */
function isListening(port) {
  return new Promise(resolve => {
    const socket = net.connect({ host: '127.0.0.1', port })
    socket.setTimeout(500)
    socket.once('connect', () => { socket.destroy(); resolve(true) })
    socket.once('timeout', () => { socket.destroy(); resolve(false) })
    socket.once('error', () => resolve(false))
  })
}

/** One HTTP request to the local server -> { status, body }. Never follows redirects. */
function request(url, method) {
  return new Promise((resolve, reject) => {
    const headers = method === 'POST' ? { 'Content-Length': 0 } : {}
    const req = http.request(url, { method, headers, timeout: 3000 }, res => {
      let body = ''
      res.setEncoding('utf8')
      res.on('data', chunk => { body += chunk })
      res.on('end', () => resolve({ status: res.statusCode, body }))
    })
    req.on('timeout', () => req.destroy(new Error('timeout')))
    req.on('error', reject)
    req.end()
  })
}

/** A saved page address still works when the server accepts its token: it answers with a redirect. */
async function tokenAccepted(url) {
  try {
    return (await request(url, 'GET')).status === 302
  } catch (error) {
    return false
  }
}

/**
 * The page address (with its access token) of a running server: the one on the port, or a new one.
 * Throws an Error with a readable message when there is none.
 */
async function ensureServer({ port, python, agent, home }) {
  const urlFile = path.join(home, `app-url-${port}.txt`)
  const logFile = path.join(home, `server-${port}.log`)
  const errorFile = logFile + '.err'

  if (await isListening(port)) {
    // a second window, or a server still finishing a turn after its window closed: reuse it
    const known = readText(urlFile).trim()
    if (known.includes(`127.0.0.1:${port}/`) && await tokenAccepted(known)) return known
    throw failure('window.portTaken', { port })
  }
  if (!agent || !fs.existsSync(agent)) {
    throw failure('window.noAgent', { path: agent || '-' })
  }

  fs.mkdirSync(home, { recursive: true })
  const out = fs.openSync(logFile, 'w')
  const err = fs.openSync(errorFile, 'w')
  let exited = false
  try {
    startedServer = spawn(python, [agent, '--app', '--serve', '--port', String(port)], {
      cwd: os.homedir(),
      detached: true,           // it may outlive the window: a running turn is finished first
      windowsHide: true,        // no console window on Windows
      stdio: ['ignore', out, err],
      env: { ...process.env, PYTHONUTF8: '1', PYTHONIOENCODING: 'utf-8' },
    })
  } finally {
    fs.closeSync(out)
    fs.closeSync(err)
  }
  startedServer.once('exit', () => { exited = true })
  startedServer.once('error', error => {
    exited = true
    fs.appendFileSync(errorFile, `Could not start ${python}: ${error.message}\n`)
  })
  startedServer.unref()

  // The server prints its address as the first line of its log.
  const deadline = Date.now() + START_TIMEOUT_MS
  while (Date.now() < deadline) {
    await sleep(150)
    const found = /maxedcode app: (http\S+)/.exec(readText(logFile))
    if (found) {
      fs.writeFileSync(urlFile, found[1], 'ascii')
      return found[1]
    }
    if (exited) break
  }
  stopStartedServer()
  const errors = readText(errorFile).trim().slice(-1500)
  throw failure('window.serverDidNotStart', { details: errors || logFile })
}

/** The /api/quit address of the server behind a page address. */
function quitUrl(pageUrl, query) {
  return pageUrl.replace('/?t=', '/api/quit?t=') + '&' + query
}

/** What closing would leave behind: how many chats still run a turn, and a model started from here ('' = none). */
async function leftRunning(pageUrl) {
  try {
    const { running, model } = JSON.parse((await request(quitUrl(pageUrl, 'check=1'), 'POST')).body)
    return { running: running || 0, model: model || '' }
  } catch (error) {
    return { running: 0, model: '' }      // the server does not answer
  }
}

/**
 * The window closed. The server exits as soon as no turn runs (with stopTurns, running turns are stopped first; with
 * modelOff, the model started from here is turned off),
 * so the next start gets a fresh server and a downloaded update installs. If it cannot be told, the server this
 * window started is stopped.
 */
async function tellWindowClosed(pageUrl, stopTurns, modelOff) {
  try {
    await request(quitUrl(pageUrl, 'now=1' + (stopTurns ? '&stop=1' : '') + (modelOff ? '&model=1' : '')), 'POST')
  } catch (error) {
    stopStartedServer()
  }
}

/** Stops the server this window started, with everything it runs (turns, shells). */
function stopStartedServer() {
  if (!startedServer || startedServer.exitCode !== null || !startedServer.pid) return
  if (process.platform === 'win32') {
    spawnSync('taskkill', ['/PID', String(startedServer.pid), '/T', '/F'], { windowsHide: true })
  } else {
    try {
      process.kill(-startedServer.pid, 'SIGTERM')     // detached: the server leads its own process group
    } catch (error) {
      // already gone
    }
  }
}

module.exports = { ensureServer, leftRunning, tellWindowClosed }
