// Voice in the window (maxedcode/voice): the wave button connects the open chat to the microphone — what is said goes
// into it, answers are read aloud as they are written; the microphone button dictates into the input, and
// during a talk it switches the microphone off and on. The voice is a
// process of its own; this page follows its events and passes the turn's text to it.
(function () {
  'use strict'
  var mx = window.mx, el = mx.el, api = mx.api
  var talk = document.getElementById('voice-talk'), dict = document.getElementById('voice-dictate')
  var info = null                          // /api/voice
  var starting = false                     // the voice loads (~4 s); a click meanwhile takes it back
  var attached = false, dictating = false, state = '', at = -1, following = false
  var think = '', thinkAt = 0
  var turnChat = null, buf = '', timer = null, chain = Promise.resolve()

  var TEXT = {
    intro: ['Разговор с агентом голосом. Распознавание речи и голос работают на этом компьютере, запись никуда не отправляется.', 'Talk to the agent. Speech recognition and the voice run on this PC; no recording leaves it.'],
    install: ['Скачать и включить', 'Download and turn on'], needs: ['Нужно скачать один раз', 'One download'], mb: ['МБ', 'MB'],
    service: ['Джарвис', 'Jarvis'], serviceOn: ['Работает: позови по имени из любой программы', 'Running: call it by name from any program'], serviceOff: ['Выключен', 'Off'],
    auto: ['Включать вместе с окном', 'Start with the window'],
    wake: ['Отзываться на имя', 'Wake up to its name'], wakeSub: ['Микрофон слушает постоянно. Выключено: только по кнопке и клавишам', 'The microphone listens all the time. Off: only buttons and the hotkey'],
    word: ['Имя', 'Name'], wordSub: ['Несколько вариантов через запятую', 'Several, separated by commas'],
    owner: ['Слушать только меня', 'Answer only me'], ownerSub: ['Выключено: отвечает любому', 'Off: it answers anybody'],
    ownerNew: ['Выключено: отвечает любому. Чтобы включить, прочитай вслух 4 фразы (модель 28 МБ, запись не хранится)', 'Off: it answers anybody. To turn it on, read 4 lines aloud (a 28 MB model; no recording is kept)'],
    ownerOn: ['Другие голоса не слушает. Это удобство, а не защита: запись твоего голоса он может принять', 'Other voices are ignored. A convenience, not a lock: a recording of your voice may pass'],
    ownerLast: ['Последняя фраза: сходство {a}, нужно {b}', 'Last phrase: likeness {a}, needed {b}'],
    again: ['Выучить заново', 'Learn again'], forget: ['Забыть голос', 'Forget the voice'], cancel: ['Отмена', 'Cancel'],
    read: ['Прочитай вслух', 'Read aloud'], ofN: ['{n} из {of}', '{n} of {of}'], learned: ['Голос выучен: отвечаю только тебе', 'Your voice is learned: only you are answered'],
    notLearned: ['Голос не выучен', 'The voice was not learned'],
    whyshort: ['Слишком коротко, ещё раз', 'Too short, once more'], whyother: ['Не похоже на прошлую фразу, ещё раз', 'Unlike the line before, once more'],
    hotkey: ['Клавиши вызова', 'Hotkey'], hotkeySub: ['Работают в любой программе', 'Works in any program'],
    voice: ['Голос', 'Voice'], voiceN: ['Голос', 'Voice'], voiceWin: ['Голос Windows', 'Windows voice'], sample: ['Послушать', 'Listen'],
    speed: ['Скорость речи', 'Speed'], speak: ['Отвечать вслух', 'Answer aloud'],
    barge: ['Перебивать', 'Interrupting'], bargeSub: ['Что останавливает его речь', 'What stops it while it speaks'],
    bargeAny: ['Любая речь', 'Any speech'], bargeWord: ['Только имя', 'Only its name'], bargeOff: ['Нельзя', 'Nothing'],
    side: ['Говорить во время работы', 'Talk while it works'], progress: ['Сообщать, чем занят', 'Say what it is doing'],
    progressSub: ['Когда долго работает молча', 'When it works silently for long'],
    slotsWait: ['Смотрю, сколько запросов сразу принимает модель…', 'Looking how many requests the model takes at once…'],
    slotsOff: ['Модель сейчас не отвечает', 'The model does not answer now'],
    slotsHow: ['Запросов сразу', 'Requests at once'], slotsHowSub: ['Сколько слотов у модели. Авто: спросить у сервера', 'How many slots the model has. Auto: ask the server'],
    slotsAuto: ['Авто', 'Auto'], slotsUnknown: ['Сервер не сообщил, сколько запросов принимает сразу: считаю, что один. Если больше, укажи ниже', 'The server did not say how many requests it takes at once: one is assumed. If it takes more, set it below'],
    slotsOne: ['Модель принимает один запрос: пока она работает, сразу звучит готовая фраза, а ответ приходит после текущего шага. Для живого разговора запусти её на 2 запроса сразу', 'The model takes one request: while it works a ready phrase comes at once and the answer after the current step. For a real talk start it with 2 requests at once'],
    slotsMany: ['Запросов сразу: {n}, свободно сейчас: {f}', 'Requests at once: {n}, free now: {f}'],
    follow: ['Слушать после ответа', 'Listen after an answer'], followSub: ['Сколько можно продолжать без имени', 'How long the name is not needed'], sec: ['с', 's'],
    mode: ['Что можно без спроса', 'Without asking'], modeSub: ['Для разговора без окна. В чате действует режим чата', 'When no window is connected. In a chat, the chat\'s own mode applies'],
    modeAuto: ['Всё, кроме необратимого', 'All but the irreversible'], modeManual: ['Спрашивать голосом', 'Ask aloud'], modePlan: ['Только смотреть', 'Only look'],
    computer: ['Управление компьютером', 'Control of the computer'], computerSub: ['Открывать программы, нажимать кнопки, печатать, менять громкость. Со следующего сообщения', 'Open programs, press buttons, type, set the volume. From the next message on'],
    mic: ['Микрофон', 'Microphone'], speaker: ['Колонки', 'Speakers'], def: ['Как в системе', 'System default'],
    orb: ['Значок на экране', 'Mark on the screen'], orbSub: ['Наведи на него мышь: микрофон, новый разговор, закрыть', 'Point at it: microphone, new conversation, close'],
    orbActive: ['Только при разговоре', 'Only during a talk'], orbAlways: ['Всегда', 'Always'], orbOff: ['Не показывать', 'Never'], sounds: ['Звуковые сигналы', 'Sounds'],
    connected: ['Говори, я слушаю', 'Go ahead, I am listening'], starting: ['Включаю голос…', 'Starting the voice…'], off: ['Голос выключен', 'Voice is off'],
    offStays: ['Чат отключён. Джарвис ещё отзывается на имя; выключить совсем: Настройки → Голос', 'Chat disconnected. Jarvis still answers to its name; to turn it off: Settings → Voice'],
    busy: ['Джарвис сейчас занят другим делом', 'Jarvis is busy with something else'], failed: ['Голос не включился', 'The voice did not start'],
    st: { speaker: ['Модель голоса', 'Voice model'], packages: ['Пакеты', 'Packages'], vad: ['Детектор речи', 'Speech detector'], tts: ['Голос', 'Voice'], unpack: ['распаковка', 'unpacking'],
      giga: ['Распознавание речи', 'Speech recognition'], parakeet: ['Распознавание речи', 'Speech recognition'], sense: ['Распознавание речи', 'Speech recognition'], qwen: ['Распознавание речи', 'Speech recognition'] },
    lang: ['На каком языке говорим', 'Spoken language'], langSub: ['Распознавание, голос и команды «стоп», «да», «нет»', 'Recognition, the voice and the words stop, yes, no'], langAuto: ['Авто', 'Auto'],
    langNeed: ['Для этого языка нужно своё распознавание', 'This language needs its own recognizer'],
    zhVoice: ['Для китайского нужен голос Windows: Параметры → Время и язык → Речь', 'Chinese needs a Windows voice: Settings → Time & language → Speech'],
  }
  function pickLang(x) { return x ? x[mx.lang() === 'ru' ? 0 : 1] : '' }
  function t(k) { return pickLang(TEXT[k]) }

  function post(body) { return api('/api/voice', body) }
  // One after another: a sentence must not overtake the one before it
  function turn(phase, more) {
    var body = { do: 'turn', phase: phase }
    Object.keys(more || {}).forEach(function (k) { body[k] = more[k] })
    chain = chain.then(function () { return post(body) }).catch(function () {})
  }
  function flush() {
    clearTimeout(timer)
    timer = null
    if (buf) { turn('delta', { text: buf }); buf = '' }
  }

  // ── the chat's turn, read aloud ──
  mx.hook(function (chat, ev) {
    if (ev.type === '_start') {
      if (!attached || chat !== mx.chat()) return
      turnChat = chat
      turn('start', { prompt: ev.text })
      return
    }
    if (ev.type === 'btw' && /<voice-aside /.test(ev.question || '')) {
      if (chat === turnChat) turn('aside', { question: ev.question, text: String(ev.text || ''), stopped: !!ev.stopped })
      return true
    }
    if (chat !== turnChat) return
    if (ev.type === 'delta') {
      if (ev.reset) { buf = ''; turn('reset') }
      if (ev.reasoning) {                    // the second voice knows what the turn is thinking about
        think = (think + ev.reasoning).slice(-1500)
        if (Date.now() - thinkAt > 2500) { thinkAt = Date.now(); turn('think', { text: think }); think = '' }
      }
      if (ev.text && !ev.reset) { buf += ev.text; if (!timer) timer = setTimeout(flush, 120) }
      return
    }
    if (ev.type === 'assistant') {
      flush()
      var msg = ev.message || {}
      turn('message', { text: String(msg.content || ''), calls: (msg.tool_calls || []).map(function (c) {
        return { name: (c.function || {}).name, arguments: String((c.function || {}).arguments || '').slice(0, 200) }
      }) })
    }
    else if (ev.type === 'result') turn('result', { text: String(ev.result || '') })
    else if (ev.type === 'approval') { flush(); turn('approval', { id: ev.id, tool: ev.tool, input: ev.input || {} }) }
    else if (ev.type === 'approval_result') turn('approved')
    else if (ev.type === '_end') { flush(); turn('end', { error: ev.error || '', stopped: !!ev.stopped }); turnChat = null }
  })

  // ── events of the voice ──
  function follow() {
    if (following) return
    following = true
    ;(function next() {
      if (!attached && !dictating) { following = false; return }
      fetch('/api/voice-events?wait=20&from=' + at).then(function (r) { return r.json() }).then(function (r) {
        if (r.off) { lost(); following = false; return }
        at = r.next
        r.events.forEach(event)
        next()
      }).catch(function () { setTimeout(next, 1500) })
    })()
  }
  function event(ev) {
    var chat = turnChat || mx.chat()
    if (ev.type === 'command') mx.say(mx.chat(), ev.message, ev.text)
    else if (ev.type === 'stop') mx.stop(chat)
    else if (ev.type === 'question') {       // no free slot: the turn answers it after its step, as /btw
      api('/api/btw', { session: chat.id, question: ev.question, cwd: chat.cwd }).then(function (r) {
        if (!r.queued) turn('aside', { question: ev.question, text: r.text || '' })
      }).catch(function () { turn('aside', { question: ev.question, text: '' }) })
    }
    else if (ev.type === 'side') { if (!ev.passed) mx.side(chat, ev.text, ev.answer) }
    else if (ev.type === 'approve') api('/api/approve', { id: ev.id, decision: ev.ok ? 'allow' : 'deny' })
    else if (ev.type === 'dictation') mx.insert(ev.text)
    else if (ev.type === 'state') { state = ev.state; if (dictating && state !== 'dictate' && state !== 'speak') dictating = false; draw() }
    else if (ev.type === 'attached' && attached && ev.name !== 'window') { attached = false; draw() }
    else if (ev.type === 'error') mx.toast(String(ev.text).split('\n').pop(), 5000)
    else if (ev.type === 'quit') lost()
  }
  function lost() { attached = dictating = starting = false; state = ''; draw(); load() }
  // "v-": a bare "think" is also the class of the chat's reasoning block, whose padding and scrollbars broke the button
  function draw() {
    talk.className = 'round-btn voice-btn' + (attached ? ' on v-' + state : starting ? ' starting' : '')
    var muted = attached && state === 'off', key = !attached ? 'voiceDictate' : muted ? 'voiceUnmute' : 'voiceMute'
    dict.className = 'round-btn voice-btn' + (dictating ? ' on v-dictate' : muted ? ' muted' : '')
    if (dict.dataset.tTitle === key) return
    dict.dataset.tTitle = key
    dict.dataset.icon = muted ? 'micOff' : 'mic'
    dict.innerHTML = mx.icon(dict.dataset.icon)
    mx.title(dict, key)
  }

  // ── buttons ──
  function ready(then) {
    load().then(function () {
      if (!info || !info.ready) { mx.openSection('voice'); return }
      if (info.running) return then()
      mx.toast(t('starting'), 8000)
      starting = true
      draw()
      // started by a button of the chat: it ends with the talk, unless it is to run with the window
      post({ do: 'start', session: !mx.pref('voiceAuto', false) }).then(function (r) {
        if (!starting) return              // taken back meanwhile
        starting = false
        draw()
        if (r.error) return mx.toast(t('failed') + ': ' + r.error, 6000)
        then()
      })
    })
  }
  // from now on: the events of before are not this page's
  function listenFrom(then) {
    api('/api/voice-events?wait=0&from=-1').then(function (r) { if (!following) at = r.next; then() })
  }
  function takeBack() {
    starting = false
    draw()
    post({ do: 'quit' })
    mx.toast(t('off'))
  }
  talk.onclick = function () {
    if (starting) return takeBack()
    if (attached) {
      attached = false
      draw()
      post({ do: 'detach', name: 'window' }).then(function (r) { mx.toast(t(r.ended || r.error ? 'off' : 'offStays'), r.ended || r.error ? 0 : 5000) })
      return
    }
    ready(function () {
      listenFrom(function () {
        post({ do: 'attach', name: 'window' }).then(function (r) {
          if (r.error) return mx.toast(r.error === 'busy' ? t('busy') : r.error, 4000)
          attached = true
          draw()
          follow()
          post({ do: 'listen' })
          mx.toast(t('connected'))
        })
      })
    })
  }
  dict.onclick = function () {
    if (starting) return takeBack()
    if (attached) {                          // a talk: only the microphone, the answer goes on
      post({ do: 'mute', on: state !== 'off' }).then(function (r) { if (r.error) mx.toast(r.error, 4000) })
      return
    }
    if (dictating) { dictating = false; draw(); post({ do: 'dictate', on: false }); return }
    ready(function () {
      listenFrom(function () {
        post({ do: 'dictate', on: true }).then(function (r) {
          if (r.error) return mx.toast(r.error, 4000)
          dictating = true
          draw()
          follow()
          document.getElementById('input').focus()
        })
      })
    })
  }

  // ── Settings -> Voice ──
  var devices = null, computer = null, slots = null
  function load() { return api('/api/voice').then(function (r) { info = r; return r }, function () { info = null }) }
  function set(values) {
    return post({ do: 'settings', values: values }).then(function (r) {
      if (r.error) mx.toast(r.error, 4000)
      else if (info) info.settings = r.settings
    })
  }
  function refresh() {
    load().then(function () {
      if (info && info.running) post({ do: 'devices' }).then(function (d) { if (d && d.in) { devices = d; render() } })
      if (info && info.running) post({ do: 'slots' }).then(function (r) { slots = r && r.total !== undefined ? r : null; render() })
      render()
      if (info && info.job && info.job.busy) setTimeout(refresh, 700)
    })
    api('/api/settings').then(function (d) { computer = !!(d.values && d.values.computer_tool); render() }, function () {})
  }
  // the owner's voice: the page shows the lines, the service listens to them
  var learning = false, drawn = '', silent = 0
  function learn() {
    learning = true
    drawn = ''
    silent = 0
    post({ do: 'learn', on: true }).then(watch)
  }
  function watch() {
    load().then(function () {
      var job = (info && info.job) || {}
      if (info && (job.busy || info.lesson)) {
        var now = JSON.stringify([info.lesson, job.what, Math.round(job.part * 100)])
        if (now !== drawn) { drawn = now; render() }       // not under a click on Cancel
        return void setTimeout(watch, 400)
      }
      if (!job.error && (!info || !info.running) && silent++ < 8) return void setTimeout(watch, 400)      // a busy PC answered late
      learning = false
      if (job.error) mx.toast(job.error === 'busy' ? t('busy') : job.error, 5000)
      else mx.toast(t(info && info.learned ? 'learned' : 'notLearned'), 4000)
      refresh()
    })
  }
  function ownerRow(s, job, add) {
    var box = el('div', 'pick-row'), sub = t(s.owner && info.known ? 'ownerOn' : info.known ? 'ownerSub' : 'ownerNew')
    if (learning) {
      var l = info.lesson, card = el('div', 'voice-lesson')
      if (l) {
        card.appendChild(el('div', 'muted', t('read') + ', ' + t('ofN').replace('{n}', l.n + 1).replace('{of}', l.of)))
        card.appendChild(el('div', 'voice-line', l.line))
        if (l.why) card.appendChild(el('div', 'voice-why', t('why' + l.why)))
      } else card.appendChild(el('div', 'muted', job.what ? pickLang(TEXT.st[job.what.split(' ')[0]]) + ' ' + Math.round(job.part * 100) + '%' : t('starting')))
      if (l) card.appendChild(mx.button(t('cancel'), function () { post({ do: 'learn', on: false }) }))
      return add('owner', card, '', true)
    }
    if (s.owner && info.known && typeof info.score === 'number') sub += '. ' + t('ownerLast').replace('{a}', info.score.toFixed(2)).replace('{b}', info.need.toFixed(2))
    if (info.known) {
      box.appendChild(mx.button(t('again'), learn))
      box.appendChild(mx.button(t('forget'), function () { post({ do: 'forget' }).then(refresh) }))
    }
    box.appendChild(mx.toggle(!!(s.owner && info.known), function (on) {
      if (on && !info.known) learn()
      else set({ owner: on }).then(refresh)
    }))
    add('owner', box, sub)
  }
  function field(key, value, hint) {
    var i = mx.inputEl(hint || '', value)
    i.onchange = function () { var v = {}; v[key] = i.value; set(v) }
    return i
  }
  function flag(key) { return mx.toggle(!!info.settings[key], function (on) { var v = {}; v[key] = on; set(v) }) }
  function choice(key, options) {
    return mx.pick(options, info.settings[key], function (x) { var v = {}; v[key] = x; set(v) })
  }
  function render() {
    var tab = document.getElementById('tab-voice')
    if (!tab || tab.contains(document.activeElement) && document.activeElement.tagName === 'INPUT') return
    mx.sectionHead(tab, pickLang(['Голос', 'Voice']), t('intro'))
    if (!info) { tab.appendChild(el('p', 'muted', '…')); return }
    var s = info.settings, job = info.job || {}
    if (job.error) tab.appendChild(el('div', 'error-box', job.error))
    var names = {}
    info.languages.forEach(function (x) { names[x[0]] = x[1] })
    tab.appendChild(el('div', 'set-rows flat')).appendChild(mx.row(t('lang'), t('langSub') + (info.chosen === 'zh' ? '. ' + t('zhVoice') : ''),
      mx.pick([['', t('langAuto') + (s.language ? '' : ': ' + names[info.chosen])]].concat(info.languages), s.language, function (x) { set({ language: x }).then(refresh) })))
    if (!info.ready) {
      if (info.running) tab.appendChild(el('p', 'muted', t('langNeed')))
      if (job.busy) {
        var part = job.what.split(' ')
        tab.appendChild(el('div', '', pickLang(TEXT.st[part[0]]) + (part[1] ? ', ' + pickLang(TEXT.st[part[1]]) : '') + ' ' + Math.round(job.part * 100) + '%'))
        var bar = tab.appendChild(el('div', 'voice-bar')), fill = bar.appendChild(el('i'))
        fill.style.width = Math.round(job.part * 100) + '%'
      } else {
        tab.appendChild(el('p', 'muted', t('needs') + ': ~' + info.need_mb + ' ' + t('mb')))
        var go = tab.appendChild(el('button', 'btn', t('install')))
        go.onclick = function () { go.disabled = true; post({ do: 'install' }).then(function (r) { info = r; render(); setTimeout(refresh, 700) }) }
      }
      return
    }
    var rows = tab.appendChild(el('div', 'set-rows flat'))
    function add(key, control, sub, wide) { rows.appendChild(mx.row(t(key), sub === undefined ? '' : sub, control, wide)) }
    rows.appendChild(mx.row(t('service'), info.running ? t('serviceOn') : t('serviceOff'), mx.toggle(info.running, function (on) {
      if (on) mx.toast(t('starting'), 8000)
      post({ do: on ? 'start' : 'quit' }).then(function (r) { if (r.error && r.error !== 'stopped') mx.toast(t('failed') + ': ' + r.error, 6000); setTimeout(refresh, on ? 0 : 600) })
    })))
    add('auto', mx.toggle(mx.pref('voiceAuto', false), function (on) { mx.setPref('voiceAuto', on); if (on) post({ do: 'keep' }) }))
    add('wake', flag('wake'), t('wakeSub'))
    add('word', field('word', s.word, info.names), t('wordSub'))
    ownerRow(s, job, add)
    add('hotkey', field('hotkey', s.hotkey), t('hotkeySub'))
    if (computer !== null) add('computer', mx.toggle(computer, function (on) {
      computer = on
      api('/api/settings', { computer_tool: on ? true : null }).then(function (d) { if (d.error) mx.toast(d.error, 4000) })
    }), t('computerSub'))
    add('mode', choice('mode', [['auto', t('modeAuto')], ['manual', t('modeManual')], ['plan', t('modePlan')]]), t('modeSub'))
    var voices = [], box = el('div', 'pick-row')
    for (var i = 0; i < 10; i++) voices.push([i, t('voiceN') + ' ' + (i + 1)])
    voices.push([-1, t('voiceWin')])
    box.appendChild(choice('voice', voices))
    if (info.running) box.appendChild(mx.button(t('sample'), function () { post({ do: 'say', text: info.sample }) }))
    add('voice', box)
    add('speed', choice('speed', [[0.9, '0.9×'], [1.05, '1×'], [1.2, '1.15×'], [1.35, '1.3×'], [1.5, '1.5×']]))
    add('speak', flag('speak'))
    add('barge', choice('barge', [['any', t('bargeAny')], ['word', t('bargeWord')], ['off', t('bargeOff')]]), t('bargeSub'))
    var many = !info.running ? '' : !slots ? t('slotsWait') : !slots.up ? t('slotsOff') : !slots.known ? t('slotsUnknown') : slots.total < 2 ? t('slotsOne')
      : t('slotsMany').replace('{n}', slots.total).replace('{f}', slots.free)
    add('side', flag('side'), many)
    if (s.side) {
      var counts = [0, 1, 2, 3, 4, 6, 8]
      if (counts.indexOf(s.slots) < 0) counts.push(s.slots)
      add('slotsHow', mx.pick(counts.map(function (n) { return [n, n ? String(n) : t('slotsAuto') + (slots && slots.up && slots.known && !s.slots ? ': ' + slots.total : '')] }), s.slots, function (n) {
        set({ slots: n }).then(refresh)
      }), t('slotsHowSub'))
    }
    add('progress', flag('progress'), t('progressSub'))
    add('follow', choice('follow', [0, 6, 12, 20, 40].map(function (n) { return [n, n + ' ' + t('sec')] })), t('followSub'))
    if (devices) {
      ;[['mic', 'in'], ['speaker', 'out']].forEach(function (x) {
        add(x[0], choice(x[0], [['', t('def')]].concat(devices[x[1]].map(function (n) { return [n, n] }))))
      })
    }
    add('sounds', flag('sounds'))
    add('orb', choice('orb', [['active', t('orbActive')], ['always', t('orbAlways')], ['off', t('orbOff')]]), t('orbSub'))
  }
  mx.renderVoice = refresh

  load().then(function () { if (info && info.ready && !info.running && mx.pref('voiceAuto', false)) post({ do: 'start' }) })
  window.addEventListener('pagehide', function () {
    if (attached) navigator.sendBeacon('/api/voice', new Blob([JSON.stringify({ do: 'detach', name: 'window' })], { type: 'application/json' }))
  })
})()
