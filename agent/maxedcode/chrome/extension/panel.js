// The maxedcode side panel: a chat with the local maxedcode agent, right in the browser. Each message is one turn
// of maxedcode that the native host runs (host.py Runs); its stream-json events come back through background.js.
// The chat is an ordinary maxedcode session ("app-…", in the shared folder): the maxedcode window shows it too.
'use strict'

// The maxedcode window's language when it is known (background.js setLang), else the browser's
let dict = null
const t = function (k) { return (dict && dict[k] && dict[k].message) || chrome.i18n.getMessage(k) || k }
const $ = function (id) { return document.getElementById(id) }
const texts = new WeakMap()    // node -> function that builds its text again when the language changes (tf)
const KEEP_TURNS = 30          // turns of the chat kept in storage for a reopened panel
const STORE_CHARS = 4000       // a stored event's text is cut to this

let port = null
let status = { on: true, ready: false }
let session = null             // maxedcode session id of this chat
let chat = []                  // [{prompt, run, events}] — what a reopened panel draws again
let mode = 'manual'
let effort = ''                // reasoning depth of the turns ('' = maxedcode's own saved default)
let turn = null                // the running turn (Turn)
let windowId = null
let voice = { on: false, dictating: false, state: '' }   // the talk with maxedcode's voice (host.py Voice), when it is this panel's
let dictatedBefore = null      // the input as it was before the phrase being dictated: its words so far follow it
let waiting = []               // messages sent to the running turn that it has not read: [{text, el}]

// ── setup ──

function translate(redraw) {
  document.documentElement.lang = (dict && dict.lang) || chrome.i18n.getUILanguage()
  document.querySelectorAll('[data-t]').forEach(function (n) { n.textContent = t(n.dataset.t) })
  document.querySelectorAll('[data-ph]').forEach(function (n) { n.placeholder = t(n.dataset.ph) })
  document.querySelectorAll('[data-title]').forEach(function (n) { n.title = t(n.dataset.title) })
  document.querySelectorAll('[data-tf]').forEach(function (n) { const f = texts.get(n); if (f) n.textContent = f() })
  if (!redraw) return
  setStatus(status)                        // its texts are set from status, not from data-t
  drawSeats()
  drawVoice()
}

// A text built from translated parts (a step label, an error with details): kept as a function, so translate()
// builds it again in the new language
function tf(node, f) {
  texts.set(node, f)
  node.dataset.tf = ''
  node.textContent = f()
  return node
}

// el() whose text is one message: data-t, so translate() redraws it
function elt(tag, cls, key) {
  const n = el(tag, cls, t(key))
  n.dataset.t = key
  return n
}

async function useLang(lang) {
  dict = null
  if (lang) {
    try {
      dict = await (await fetch(chrome.runtime.getURL('_locales/' + lang + '/messages.json'))).json()
      dict.lang = lang
    } catch (e) { dict = null }
  }
  translate(true)
}
translate()
chrome.storage.local.get('appLang').then(function (s) { if (s.appLang) useLang(s.appLang) })
chrome.windows.getCurrent().then(function (w) {
  windowId = w.id
  if (port) port.postMessage({ type: 'here', windowId: windowId })
  showPage()
})

chrome.storage.local.get(['panelSession', 'panelChat', 'panelMode', 'panelEffort']).then(function (s) {
  session = s.panelSession || null
  chat = Array.isArray(s.panelChat) ? s.panelChat : []
  setMode(s.panelMode || 'manual')
  setEffort(s.panelEffort || '')
  chat.forEach(function (c) { drawStored(c) })
  connect()
})

function connect() {
  port = chrome.runtime.connect({ name: 'panel' })
  port.onMessage.addListener(onMessage)
  if (windowId !== null) port.postMessage({ type: 'here', windowId: windowId })
  port.onDisconnect.addListener(function () { port = null; setTimeout(connect, 500) })
}

function onMessage(msg) {
  if (msg.type === 'state') {
    setStatus(msg)
    if (msg.voice) onVoice(msg.voice)
    const c = msg.current
    // a turn that went on while the panel was closed: draw it from the background's copy
    if (c && session && c.session === session && !(turn && turn.id === c.run)) {
      const stored = chat.find(function (x) { return x.run === c.run })
      const box = stored && stored.el
      if (box) box.remove()
      const view = new Turn(stored ? stored.prompt : '', c.run)
      c.events.forEach(function (e) { view.event(e, true) })
      if (stored) stored.events = c.events.map(storable)
      if (!c.done) { turn = view; busy(true) }
    }
  } else if (msg.type === 'status') {
    setStatus(msg)
  } else if (msg.type === 'lang') {
    useLang(msg.lang)
  } else if (msg.type === 'voice') {
    onVoice(msg)
  } else if (msg.type === 'agent' && msg.event.type === 'steer_left') {
    unread(msg.event.items || [])
  } else if (msg.type === 'agent' && msg.event.type === 'steer') {
    taken(msg.event.text)
  } else if (msg.type === 'agent' && turn && msg.run === turn.id) {
    turn.event(msg.event)
  }
}

// "This page" is the tab the user looks at: its title is in the strip at the top
function showPage() {
  if (windowId === null) return
  chrome.tabs.query({ active: true, windowId: windowId }).then(function (tabs) {
    const tab = tabs[0]
    $('page').textContent = (tab && (tab.title || tab.url)) || ''
    $('page').title = (tab && tab.url) || ''
  }, function () {})
}
chrome.tabs.onActivated.addListener(showPage)
chrome.tabs.onUpdated.addListener(function (_id, change) { if (change.title || change.url) showPage() })

function setStatus(s) {
  status = s
  $('dot').className = 'dot' + (s.on && s.ready ? ' on' : '')
  $('dot').title = s.on && s.ready ? t('connected') : t('notConnected')
  $('on').checked = s.on
  const banner = $('banner')
  banner.hidden = s.on && s.ready
  banner.textContent = ''
  if (!s.on) {
    banner.append(t('offBanner'))
    const b = document.createElement('button')
    b.textContent = t('turnOn')
    b.onclick = function () { port && port.postMessage({ type: 'on', on: true }) }
    banner.append(b)
  } else if (!s.ready) {
    banner.textContent = t('notConnected') + '. ' + t('notConnectedSub')
  }
  if (turn && !(s.on && s.ready)) turn.event({ type: 'exit', code: -1, error: 'not connected' })
  updateSend()
}

$('on').onchange = function () { port && port.postMessage({ type: 'on', on: $('on').checked }) }
$('menu-btn').onclick = function () {
  $('menu').hidden = !$('menu').hidden
  $('menu-btn').setAttribute('aria-expanded', String(!$('menu').hidden))
}
$('new').onclick = function () {
  if (turn) return
  session = null
  chat = []
  save()
  document.querySelectorAll('#log > .turn, #log > .side').forEach(function (n) { n.remove() })
  $('empty').hidden = false
  $('input').focus()
}

// ── the two choices in the input: the mode, and how long the agent thinks ──

const MODES = { plan: ['plan', 'planSub'], manual: ['ask', 'askSub'], auto: ['auto', 'autoSub'] }
// Reasoning depth of the agent's turns, like the CLI's /effort; '' = maxedcode's own saved default
const EFFORTS = { '': 'efDefault', off: 'efOff', low: 'efLow', medium: 'efMedium', high: 'efHigh', ultra: 'efUltra' }

function setMode(m) {
  mode = MODES[m] ? m : 'manual'
  chrome.storage.local.set({ panelMode: mode })
  // a running turn takes it from its next step, the voice knows what may be done early
  if (port && (turn || voice.on)) port.postMessage({ type: 'mode', run: turn ? turn.id : '', mode: mode })
  drawSeats()
}

function setEffort(e) {
  effort = e in EFFORTS ? e : ''
  chrome.storage.local.set({ panelEffort: effort })
  drawSeats()
}

function drawSeats() {
  $('mode').firstElementChild.textContent = t(MODES[mode][0])
  $('effort').firstElementChild.textContent = effort ? t(EFFORTS[effort]) : t('effort')
}

$('mode').onclick = function () {
  choose($('mode'), Object.keys(MODES).map(function (m) { return { value: m, name: t(MODES[m][0]), sub: t(MODES[m][1]) } }), mode, setMode)
}
$('effort').onclick = function () {
  choose($('effort'), Object.keys(EFFORTS).map(function (e) { return { value: e, name: t(EFFORTS[e]) } }), effort, setEffort)
}

// A small menu over a button of the input: one row per choice
function choose(button, rows, now, pick) {
  const pop = $('pop'), open = button.getAttribute('aria-expanded') === 'true'
  closeMenu()
  if (open) return
  pop.textContent = ''
  rows.forEach(function (row) {
    const b = el('button', row.value === now ? 'on' : '')
    b.setAttribute('role', 'menuitemradio')
    b.setAttribute('aria-checked', String(row.value === now))
    const text = el('span', 'txt', row.name)
    if (row.sub) text.appendChild(el('span', 'sub', row.sub))
    b.append(text, check())
    b.onclick = function () { closeMenu(); pick(row.value); $('input').focus() }
    pop.appendChild(b)
  })
  button.setAttribute('aria-expanded', 'true')
  pop.hidden = false
  const at = button.getBoundingClientRect()
  pop.style.left = Math.max(12, Math.min(at.left, innerWidth - pop.offsetWidth - 12)) + 'px'
  pop.style.bottom = innerHeight - at.top + 6 + 'px'
  ;(pop.querySelector('.on') || pop.firstChild).focus()
}

function closeMenu() {
  $('pop').hidden = true
  ;['mode', 'effort'].forEach(function (id) { $(id).setAttribute('aria-expanded', 'false') })
}

function check() {
  const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg'), path = document.createElementNS('http://www.w3.org/2000/svg', 'path')
  svg.setAttribute('viewBox', '0 0 24 24')
  path.setAttribute('d', 'm5 12 5 5 9-10')
  svg.appendChild(path)
  return svg
}

document.addEventListener('mousedown', function (e) { if (!e.target.closest('#pop, .seat')) closeMenu() })
document.addEventListener('keydown', function (e) {
  const pop = $('pop')
  if (pop.hidden) return
  if (e.key === 'Escape') { closeMenu(); $('input').focus() }
  if (e.key !== 'ArrowDown' && e.key !== 'ArrowUp') return
  e.preventDefault()
  const rows = [...pop.children], i = rows.indexOf(document.activeElement)
  rows[(i + (e.key === 'ArrowDown' ? 1 : rows.length - 1)) % rows.length].focus()
})
addEventListener('resize', closeMenu)

// ── sending ──

const input = $('input')
input.addEventListener('keydown', function (e) {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); send() }
})
input.addEventListener('input', function () {
  input.style.height = 'auto'
  input.style.height = Math.min(input.scrollHeight, 200) + 'px'
  updateSend()
})
$('send').onclick = function () {
  if (turn && !input.value.trim()) stop()      // with words in the input the running turn gets them
  else send()
}
$('box').addEventListener('mousedown', function (e) { if (e.target === $('box') || e.target.classList.contains('bar')) { e.preventDefault(); input.focus() } })
document.querySelectorAll('#ideas button').forEach(function (b) { b.onclick = function () { say(b.textContent) } })

function stop() {
  if (turn && port) port.postMessage({ type: 'stop', run: turn.id })
}

function send() {
  const text = input.value.trim()
  if (!text || !say(text)) return
  input.value = ''
  input.dispatchEvent(new Event('input'))
}

// A message for the chat: a new turn, or one more message for the turn that runs (it reads it after its step).
// prompt: what the model gets when that is more than what is shown (a phrase said aloud). False: not connected.
function say(text, prompt) {
  if (!port || !status.ready || !status.on) return false
  if (turn) {
    const bubble = el('div', 'user waiting', text)
    bubble.title = t('waits')
    turn.add(bubble)
    waiting.push({ text: text, el: bubble })
    port.postMessage({ type: 'steer', run: turn.id, text: prompt || text, shown: text })
    return true
  }
  const first = !session
  if (!session) {
    session = 'app-' + stamp()
    chrome.storage.local.set({ panelSession: session })
  }
  const id = 'p' + Date.now()
  const entry = { prompt: text, run: id, events: [] }
  chat.push(entry)
  turn = new Turn(text, id)
  entry.el = turn.box
  save()
  port.postMessage({ type: 'run', run: id, session: session, prompt: prompt || text, shown: text, mode: mode, effort: effort, first: first, windowId: windowId })
  busy(true)
  return true
}

// The running turn has read a message sent to it: it is part of the chat from here on
function taken(text) {
  const i = waiting.findIndex(function (m) { return m.text === text })
  const seen = i >= 0 ? waiting.splice(i, 1)[0] : { el: null }
  if (seen.el) seen.el.remove()
  if (turn) turn.event({ type: 'steer', text: text })
}

// The turn ended before it read them: they are the next turn; after Stop they wait in the input
let left = []
function unread(items) {
  waiting.forEach(function (m) { m.el.remove() })
  waiting = []
  left = left.concat(items)
  if (!turn) sendLeft(false)
}

function sendLeft(stopped) {
  if (!left.length) return
  const shown = left.map(function (m) { return m.shown }).join('\n'), text = left.map(function (m) { return m.text }).join('\n')
  left = []
  if (stopped || !say(shown, text)) {
    input.value = [shown, input.value].filter(Boolean).join('\n')
    input.dispatchEvent(new Event('input'))
  }
}

// ── the voice: maxedcode's own (Settings → Voice), its microphone and speakers; the host talks with it ──

$('talk').onclick = function () { press('talk') }
$('mic').onclick = function () { press('dictate') }

function press(what) {
  if (!port || !status.ready || !status.on) return
  dictatedBefore = null
  port.postMessage({ type: 'voice', do: what, mode: mode, windowId: windowId })
}

function onVoice(msg) {
  const mine = msg.to === undefined || msg.to === null || msg.to === windowId
  voice = mine ? { on: !!msg.on, dictating: !!msg.dictating, state: msg.state || '' } : { on: false, dictating: false, state: '' }
  drawVoice()
  if (!mine) return
  if (msg.error) toast(msg.error === 'install' ? t('voiceInstall') : msg.error === 'busy' ? t('voiceBusy') : t('voiceFailed') + ': ' + msg.error)
  const e = msg.event
  if (!e) return
  if (e.type === 'command') {
    hear('')
    say(e.text || e.message, e.message)
  } else if (e.type === 'stop') stop()
  else if (e.type === 'side' && !e.passed) aside(e.text, e.answer)
  else if (e.type === 'hearing') e.dictation ? dictate(e.text || '', false) : hear(e.text || '')
  else if (e.type === 'dictation') dictate(e.text || '', true)
}

function drawVoice() {
  const muted = voice.on && voice.state === 'off'
  $('talk').className = 'round' + (voice.on ? ' on v-' + voice.state : voice.state === 'starting' ? ' starting' : '')
  $('mic').className = 'round' + (voice.dictating ? ' on v-dictate' : muted ? ' muted' : '')
  $('talk').dataset.title = voice.on ? 'talkEnd' : voice.state === 'starting' ? 'voiceStarting' : 'talk'
  $('mic').dataset.title = !voice.on ? 'dictate' : muted ? 'micOn' : 'micOff'
  ;['talk', 'mic'].forEach(function (id) {
    $(id).title = t($(id).dataset.title)
    $(id).setAttribute('aria-label', $(id).title)
    $(id).setAttribute('aria-pressed', String($(id).classList.contains('on')))
  })
  if (!voice.on) hear('')
}

// The words of the phrase being said in a talk, so far
function hear(words) {
  $('hearing').hidden = !words
  $('words').textContent = words
}

// Dictated words follow what the input had; the words so far are replaced as they grow
function dictate(words, whole) {
  if (dictatedBefore === null) dictatedBefore = input.value
  input.value = words ? (dictatedBefore + (dictatedBefore && !/\s$/.test(dictatedBefore) ? ' ' : '') + words) : dictatedBefore
  if (whole || !words) dictatedBefore = null
  input.dispatchEvent(new Event('input'))
  if (whole) input.focus()
}

// Said while the turn works and answered by the voice itself: shown, not in the chat's history
function aside(question, answer) {
  const box = el('div', 'side', [question, answer].filter(Boolean).join(' → '))
  if (turn) turn.add(box)
  else { $('log').appendChild(box); scroll() }
}

let toasting = null
function toast(text) {
  $('toast').textContent = text
  $('toast').hidden = false
  clearTimeout(toasting)
  toasting = setTimeout(function () { $('toast').hidden = true }, 8000)
}

function busy() {
  updateSend()
}

function updateSend() {
  const stops = !!turn && !input.value.trim()
  $('send').classList.toggle('busy', stops)
  $('send').dataset.title = stops ? 'stop' : 'send'
  $('send').title = t($('send').dataset.title)
  $('send').disabled = !stops && (!input.value.trim() || !status.ready)
  document.querySelectorAll('#ideas button').forEach(function (b) { b.disabled = !status.ready || !status.on })
}

function stamp() {
  const d = new Date(), p = function (n) { return String(n).padStart(2, '0') }
  return d.getFullYear() + p(d.getMonth() + 1) + p(d.getDate()) + '-' + p(d.getHours()) + p(d.getMinutes()) + p(d.getSeconds())
}

function storable(e) {
  const c = JSON.parse(JSON.stringify(e))
  ;['content', 'result', 'error'].forEach(function (k) { if (typeof c[k] === 'string' && c[k].length > STORE_CHARS) c[k] = c[k].slice(0, STORE_CHARS) })
  if (c.message && typeof c.message.content === 'string') c.message.content = c.message.content.slice(0, STORE_CHARS)
  return c
}

let saving = null
function save() {
  clearTimeout(saving)
  saving = setTimeout(function () {
    const kept = chat.slice(-KEEP_TURNS).map(function (c) { return { prompt: c.prompt, run: c.run, events: c.events } })
    chrome.storage.local.set({ panelChat: kept })
  }, 300)
}

function drawStored(c) {
  const view = new Turn(c.prompt, c.run)
  ;(c.events || []).forEach(function (e) { view.event(e, true) })
  c.el = view.box
}

// ── one turn: the user's message, then the agent's text, steps, approval cards and answer ──

function Turn(prompt, id) {
  this.id = id
  this.steps = {}
  this.live = null              // the text block the streamed deltas go to
  this.texts = []               // every text shown, so the final answer is not drawn twice
  this.done = false
  $('empty').hidden = true
  this.box = el('div', 'turn')
  if (prompt) this.box.appendChild(el('div', 'user', prompt))
  this.thinking = elt('div', 'thinking', 'thinking')
  this.box.appendChild(this.thinking)
  $('log').appendChild(this.box)
  scroll()
}

Turn.prototype.event = function (e, replay) {
  if (this.done) return
  if (!replay && e.type !== 'delta') {
    const entry = chat.find(function (c) { return c.run === this.id }, this)
    if (entry) { entry.events.push(storable(e)); save() }
  }
  if (e.type === 'delta') return this.delta(e)
  if (e.type === 'assistant') return this.assistant(e.message || {})
  if (e.type === 'tool_result') return this.result(e)
  if (e.type === 'approval') return this.approval(e, replay)
  if (e.type === 'approval_result') return this.approved(e)
  if (e.type === 'steer') return this.add(el('div', 'user', e.text))
  if (e.type === 'notice') return this.add(tf(el('div', 'note'), function () { return noticeText(e) }))
  if (e.type === 'result') {
    fill(e)
    return this.answer(String(e.result || ''))
  }
  if (e.type === 'exit') return this.exit(e, replay)
}

Turn.prototype.delta = function (e) {
  if (e.reset) {
    if (this.live) { this.live.el.remove(); this.live = null }
    return
  }
  if (e.text) {
    if (!this.live) {
      this.live = { raw: '', el: el('div', 'text') }
      this.box.insertBefore(this.live.el, this.thinking)
    }
    this.live.raw += e.text
    this.live.el.innerHTML = markdown(clean(this.live.raw))
    scroll()
  }
}

Turn.prototype.assistant = function (m) {
  const text = clean(String(m.content || ''))
  if (text) {
    if (!this.live) {
      this.live = { raw: '', el: el('div', 'text') }
      this.box.insertBefore(this.live.el, this.thinking)
    }
    this.live.el.innerHTML = markdown(text)
    this.texts.push(text)
  } else if (this.live) {
    this.live.el.remove()
  }
  this.live = null
  ;(m.tool_calls || []).forEach(function (c) {
    const f = c.function || {}
    let a = {}
    try { a = JSON.parse(f.arguments || '{}') } catch (err) { a = {} }
    const row = el('div', 'step')
    const mark = el('span', 'mark')
    mark.appendChild(el('span', 'spin'))
    row.append(mark, tf(el('span', 'what'), function () { return label(f.name, a) }))
    this.box.insertBefore(row, this.thinking)
    this.steps[c.id] = { row: row, mark: mark, detail: null }
    row.onclick = function () {
      const s = this.steps[c.id]
      if (s.detail) s.detail.hidden = !s.detail.hidden
    }.bind(this)
  }, this)
  scroll()
}

Turn.prototype.result = function (e) {
  const s = this.steps[e.id]
  if (!s) return
  const text = String(e.content || '')
  const failed = /^Error/.test(text) || /^The user rejected/.test(text)
  s.mark.textContent = failed ? '✕' : '✓'
  s.row.classList.toggle('err', failed)
  s.detail = el('div', 'detail', text.length > 3000 ? text.slice(0, 3000) + '\n…' : text)
  s.detail.hidden = true
  s.row.after(s.detail)
}

Turn.prototype.approval = function (e, replay) {
  const card = el('div', 'ask')
  card.appendChild(elt('div', 'head', 'apHead'))
  if (e.why) card.appendChild(tf(el('div', 'why'), function () { return whyText(e.why) }))
  const a = e.input || {}
  const forever = e.tool === 'browser' && !!a.mark        // sends, pays or deletes: asked every time
  if (e.tool === 'browser' && !a.told) card.appendChild(tf(el('pre'), function () { return label('browser', a) }))
  else card.appendChild(el('pre', '', String(a.told || a.command || a.code || a.path || a.task || JSON.stringify(a, null, 1)).slice(0, 2000)))
  const row = el('div', 'row')
  ;[['allow', 'apYes', 'yes'], ['deny', 'apNo', ''], ['always', 'apAlways', '']].forEach(function (x) {
    if (forever && x[0] === 'always') return
    const b = elt('button', x[2], x[1])
    b.onclick = function () {
      row.querySelectorAll('button').forEach(function (n) { n.disabled = true })
      port && port.postMessage({ type: 'approve', id: e.id, decision: x[0] })
    }
    row.appendChild(b)
  })
  card.appendChild(row)
  card.dataset.id = e.id
  this.add(card)
  if (!replay) notifyAsk()
}

Turn.prototype.approved = function (e) {
  const card = this.box.querySelector('.ask[data-id="' + e.id + '"]')
  if (!card) return
  const row = card.querySelector('.row')
  if (row) row.replaceWith(elt('div', 'state', e.decision === 'deny' ? 'apDenied' : 'apAllowed'))
}

Turn.prototype.answer = function (text) {
  text = clean(text)
  this.gotAnswer = true
  // a turn that ends on a question: the result is the text shown already with the question after it
  const shown = (this.texts[this.texts.length - 1] || '').trim()
  if (shown && text !== shown && text.startsWith(shown)) text = text.slice(shown.length).trim()
  if (!text || this.texts.some(function (x) { return x.trim() === text.trim() })) return
  const block = el('div', 'text')
  block.innerHTML = markdown(text)
  this.texts.push(text)
  this.add(block)
}

Turn.prototype.exit = function (e, replay) {
  if (e.code && !this.gotAnswer) {
    this.add(tf(el('div', 'error'), function () { return exitText(e) }))
  }
  this.finish()
  if (replay) return
  save()
  sendLeft(e.stopped)
}

Turn.prototype.finish = function () {
  this.done = true
  this.thinking.remove()
  this.box.querySelectorAll('.step .spin').forEach(function (n) { n.parentNode.textContent = '·' })
  if (turn === this) { turn = null; busy(false) }
}

Turn.prototype.add = function (node) {
  this.box.insertBefore(node, this.thinking.parentNode ? this.thinking : null)
  scroll()
}

// The chat's context is filling up (page texts stay in it): past BIG_FILL a line offers a new chat, which is faster
// than the automatic summary at 90%.
const BIG_FILL = 0.6
function fill(e) {
  const used = e.usage && e.usage.prompt_tokens, ctx = e.ctx
  const big = $('big')
  if (!used || !ctx || used / ctx < BIG_FILL) { big.hidden = true; return }
  big.hidden = false
  const pct = Math.round(used / ctx * 100)
  tf($('big-text'), function () { return t('bigChat').replace('{pct}', pct) })
}
$('big-new').onclick = function () { $('new').onclick(); $('big').hidden = true }

// ── helpers ──

function el(tag, cls, text) {
  const n = document.createElement(tag)
  if (cls) n.className = cls
  if (text !== undefined) n.textContent = text
  return n
}

function scroll() {
  const log = $('log')
  if (log.scrollHeight - log.scrollTop - log.clientHeight < 160) log.scrollTop = log.scrollHeight
}

function clip(s, n) { s = String(s || ''); return s.length > n ? s.slice(0, n - 1) + '…' : s }

// a model's <think> block is not part of the answer
function clean(s) { return String(s).replace(/<think>[\s\S]*?(<\/think>|$)/g, '').trim() }

function label(name, a) {
  if (name !== 'browser') return name + ' ' + clip(a.command || a.path || a.query || a.url || a.pattern || '', 80)
  if (a.task) return t('sTask') + ': ' + clip(a.task, 100)
  const n = a.ref ? ' [' + a.ref + ']' : ''
  switch (a.action) {
    case 'read': return t('sRead') + (a.find ? ' "' + clip(a.find, 40) + '"' : '')
    case 'screenshot': return t('sShot')
    case 'click': return t('sClick') + n
    case 'type': return t('sType') + n + ' "' + clip(a.text, 40) + '"'
    case 'key': return t('sKey') + ' ' + (a.keys || '')
    case 'scroll': return t('sScroll') + (DIRS[a.direction] ? ' ' + t(DIRS[a.direction]) : a.direction ? ' ' + a.direction : n)
    case 'open': return t('sOpen') + ' ' + clip(a.url, 60)
    case 'tabs': return t('sTabs')
    case 'switch': return t('sSwitch')
    case 'back': return t('sBack')
  }
  return 'browser ' + (a.action || '')
}

const DIRS = { up: 'dirUp', down: 'dirDown', top: 'dirTop', bottom: 'dirBottom' }

// Why a turn ended without an answer: 'not connected' comes from background.js, why 'start' from host.py
function exitText(e) {
  if (e.error === 'not connected') return t('notConnected')
  if (e.why === 'start') return t('notStarted') + (e.error ? '\n' + e.error : '')
  if (e.code === 1 && !e.error) return t('stopped')
  return t('failed') + (e.error ? '\n' + e.error.slice(-600) : '')
}

// headless `notice` events by kind, as the maxedcode window shows them; an unknown kind keeps its own text
function noticeText(e) {
  const key = { cut: 'noticeCut', empty: 'noticeEmpty', loop: 'noticeLoop' }[e.kind]
  return key ? t(key) : e.text || e.kind || ''
}

// An approval's reason comes in English from maxedcode (permissions.explain): its general sentences are
// translated, a specific one (why a command is dangerous) is shown as it is
const WHY = {
  'changes a file in the project': 'whyWrite',
  'only reads': 'whyRead',
  'works in your own browser, where you are logged in: it can open pages, click and type': 'whyBrowser',
  'calls an external MCP tool, which can do things outside this project': 'whyMcp',
  'runs a command': 'whyRun',
  'sends, pays, posts or deletes something, and that cannot be taken back': 'whyForever',
}
function whyText(why) { return WHY[why] ? t(WHY[why]) : why }

function notifyAsk() {
  if (document.visibilityState !== 'visible') document.title = '● maxedcode'
}
document.addEventListener('visibilitychange', function () { if (document.visibilityState === 'visible') document.title = 'maxedcode' })

// Small Markdown: paragraphs, lists, headings, code, bold, italics, links. Everything is escaped first.
function markdown(src) {
  const parts = String(src).split(/```[^\n]*\n?/)
  return parts.map(function (p, i) {
    return i % 2 ? '<pre><code>' + esc(p.replace(/\n$/, '')) + '</code></pre>' : blocks(p)
  }).join('')
}

function blocks(text) {
  const out = []
  let list = null
  text.split('\n').forEach(function (line) {
    const item = line.match(/^\s*(?:[-*•]|\d+[.)])\s+(.*)$/)
    if (item) {
      const tag = /^\s*\d/.test(line) ? 'ol' : 'ul'
      if (!list || list.tag !== tag) { if (list) out.push('</' + list.tag + '>'); list = { tag: tag }; out.push('<' + tag + '>') }
      out.push('<li>' + inline(item[1]) + '</li>')
      return
    }
    if (list) { out.push('</' + list.tag + '>'); list = null }
    const head = line.match(/^(#{1,6})\s+(.*)$/)
    if (head) out.push('<h3>' + inline(head[2]) + '</h3>')
    else if (line.trim()) out.push('<p>' + inline(line) + '</p>')
  })
  if (list) out.push('</' + list.tag + '>')
  return out.join('')
}

function inline(s) {
  return esc(s)
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<b>$1</b>')
    .replace(/(^|[^*])\*([^*\s][^*]*)\*/g, '$1<i>$2</i>')
    .replace(/\[([^\]]+)\]\((https?:[^)\s]+)\)/g, '<a href="$2" target="_blank" rel="noopener">$1</a>')
    .replace(/(^|[\s(])(https?:\/\/[^\s<)]+)/g, '$1<a href="$2" target="_blank" rel="noopener">$2</a>')
}

function esc(s) {
  return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c] })
}
