// The interface texts in every language (maxedcode/texts.csv): one row per text, its key, then one column per
// language (en, ru, ...). A new language is one more column; an empty cell falls back to English, a missing key
// to the key itself. A key may have a variant for one system, "<key>.mac" or "<key>.linux", which wins there.
// Values may hold {name} placeholders: texts.get('engKnown', { x: 'Basalt', n: 3 }).
//
// The desktop window reads its own few texts with it (dialogs, the start screen), also before the server runs.
// Everything else gets its texts from the server, which reads the same file with maxedcode/settings/texts.py (the same
// rules: tests/test_texts.py checks that both agree).
;(function (exports) {
  'use strict'

  /** CSV text -> rows of cells. A quoted cell may hold commas, line breaks and "" for a quote. */
  function parseCsv(text) {
    var rows = [], row = [], cell = '', quoted = false
    for (var i = 0; i < text.length; i++) {
      var c = text[i]
      if (quoted) {
        if (c === '"' && text[i + 1] === '"') { cell += '"'; i++ }
        else if (c === '"') quoted = false
        else cell += c
      } else if (c === '"') quoted = true
      else if (c === ',') { row.push(cell); cell = '' }
      else if (c === '\n' || c === '\r') {
        if (c === '\r' && text[i + 1] === '\n') i++
        row.push(cell); rows.push(row); row = []; cell = ''
      } else cell += c
    }
    if (cell || row.length) { row.push(cell); rows.push(row) }
    return rows
  }

  /**
   * The texts of one language: { languages, names, has(key), get(key, values) }.
   * system: 'win' | 'mac' | 'linux' for the "<key>.<system>" variants.
   */
  function textsFor(csvText, lang, system) {
    var rows = parseCsv(csvText || ''), head = rows[0] || ['key', 'en']
    var mine = head.indexOf(lang), english = head.indexOf('en'), byKey = {}, names = {}
    rows.slice(1).forEach(function (row) {
      if (!row[0]) return
      byKey[row[0]] = (mine > 0 && row[mine]) || (english > 0 && row[english]) || ''
      if (row[0] === 'languageName') head.slice(1).forEach(function (l, n) { if (row[n + 1]) names[l] = row[n + 1] })
    })
    function find(key) {
      var variant = system ? key + '.' + system : ''
      return variant && byKey[variant] !== undefined ? byKey[variant] : byKey[key]
    }
    return {
      languages: Object.keys(names),      // the languages the interface has: their languageName is filled in
      names: names,                       // language -> its own name, from the languageName row
      has: function (key) { return find(key) !== undefined },
      get: function (key, values) {
        var found = find(key)
        if (found === undefined || found === '') found = key
        Object.keys(values || {}).forEach(function (name) { found = found.split('{' + name + '}').join(String(values[name])) })
        return found
      },
    }
  }

  exports.parseCsv = parseCsv
  exports.textsFor = textsFor
})(typeof module === 'object' && module.exports ? module.exports : (window.maxedcodeTexts = {}))
