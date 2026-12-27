// Code highlighting: one pass of a combined regular expression per language family, marking keywords, strings,
// comments, numbers, calls and shell variables. Good enough to read code, not a parser. The result is a list of
// pieces of the code, each with its kind; the code block's template draws them.
import { CodePiece } from './interfaces/code-piece';

const ALIASES: Record<string, string> = {
  python: 'py', py3: 'py', javascript: 'js', typescript: 'js', ts: 'js', jsx: 'js', tsx: 'js', mjs: 'js',
  powershell: 'ps', pwsh: 'ps', ps1: 'ps', bash: 'sh', shell: 'sh', zsh: 'sh', console: 'sh', bat: 'sh', cmd: 'sh',
  jsonc: 'json', cpp: 'c', 'c++': 'c', cs: 'c', csharp: 'c', java: 'c', go: 'c', rust: 'c', rs: 'c', kotlin: 'c',
  swift: 'c', xml: 'html', svg: 'html', vue: 'html', scss: 'css', yml: 'yaml', toml: 'yaml', ini: 'yaml',
};

interface LanguageRules {
  keywords: Set<string>;
  /** Keywords in any case (PowerShell, SQL). */
  anyCase?: boolean;
  comment?: string;
  string: string;
  variable?: string;
  word?: string;
}

const DOUBLE_QUOTED = /"(?:\\.|[^"\\\n])*"/.source;
const SINGLE_QUOTED = /'(?:\\.|[^'\\\n])*'/.source;
const NEVER = /\b\B/.source;
const NUMBER = /\b0x[\da-fA-F]+\b|\b\d[\d_]*(?:\.\d+)?(?:[eE][+-]?\d+)?\b/.source;
const WORD = /[A-Za-z_$][\w$]*/.source;

function keywords(list: string): Set<string> {
  return new Set(list.split(' '));
}

const RULES: Record<string, LanguageRules> = {
  py: {
    keywords: keywords('and as assert async await break class continue def del elif else except False finally for from global if import in is lambda None nonlocal not or pass raise return True try while with yield match case self print'),
    comment: /#.*/.source,
    string: /"""[\s\S]*?"""|'''[\s\S]*?'''/.source + '|[rbfuRBFU]{0,2}' + DOUBLE_QUOTED + '|[rbfuRBFU]{0,2}' + SINGLE_QUOTED,
  },
  js: {
    keywords: keywords('async await break case catch class const continue debugger default delete do else export extends false finally for from function if import in instanceof let new null of return static super switch this throw true try typeof undefined var void while yield interface type enum implements public private protected readonly as'),
    comment: /\/\/.*|\/\*[\s\S]*?\*\//.source,
    string: /`(?:\\.|[^`\\])*`/.source + '|' + DOUBLE_QUOTED + '|' + SINGLE_QUOTED,
  },
  ps: {
    keywords: keywords('begin break catch class continue do else elseif end exit filter finally for foreach function if in param process return switch throw trap try until while -eq -ne -gt -ge -lt -le -like -notlike -match -notmatch -and -or -not -in -notin -contains'),
    anyCase: true,
    comment: /<#[\s\S]*?#>|#.*/.source,
    string: /@"[\s\S]*?"@|@'[\s\S]*?'@|"(?:`.|[^"`\n])*"|'(?:''|[^'\n])*'/.source,
    variable: /\$\{[^}]*\}|\$[\w:]+/.source,
    word: /-?[A-Za-z_][\w-]*/.source,
  },
  sh: {
    keywords: keywords('if then else elif fi for while do done case esac in function return local export echo exit set unset cd source sudo'),
    comment: /#.*/.source,
    string: /"(?:\\.|[^"\\])*"|'[^']*'/.source,
    variable: /\$\{[^}]*\}|\$\w+|%\w+%/.source,
  },
  json: { keywords: keywords('true false null'), string: DOUBLE_QUOTED },
  c: {
    keywords: keywords('auto bool break case catch char class const continue default delete do double else enum extern false final float for fn func go if impl import include int let long loop match mod mut namespace new nil null package private protected public return self short signed sizeof static struct super switch template this throw true try typedef typename union unsigned use using var virtual void volatile while string object interface override async await yield'),
    comment: /\/\/.*|\/\*[\s\S]*?\*\/|#\w+/.source,
    string: DOUBLE_QUOTED + '|' + SINGLE_QUOTED + '|' + /`[^`]*`/.source,
  },
  sql: {
    keywords: keywords('select from where and or not insert into values update set delete create table index view drop alter join left right inner outer on group by order having limit offset as distinct union all null is in like between case when then else end primary key foreign references default exists'),
    anyCase: true,
    comment: /--.*/.source,
    string: /'(?:''|[^'])*'/.source,
  },
  css: {
    keywords: keywords('important'),
    comment: /\/\*[\s\S]*?\*\//.source,
    string: /"[^"]*"|'[^']*'/.source,
    variable: /#[\da-fA-F]{3,8}\b|--[\w-]+/.source,
  },
  html: { keywords: new Set(), comment: /<!--[\s\S]*?-->/.source, string: /"[^"]*"|'[^']*'/.source, variable: /<\/?[\w:-]+|\/?>/.source },
  yaml: {
    keywords: keywords('true false null yes no on off'),
    comment: /#.*/.source,
    string: /"(?:\\.|[^"\\])*"|'[^']*'/.source,
    variable: /^[ \t-]*[\w.-]+(?=\s*[:=])/.source,
  },
};

const PATTERNS = new Map<string, RegExp>();

function patternFor(key: string, rules: LanguageRules): RegExp {
  let pattern = PATTERNS.get(key);
  if (!pattern) {
    const parts = [rules.comment ?? NEVER, rules.string, NUMBER, rules.variable ?? NEVER, rules.word ?? WORD];
    pattern = new RegExp(parts.map((part) => '(' + part + ')').join('|'), 'gm');
    PATTERNS.set(key, pattern);
  }
  return pattern;
}

/** Code cut into pieces by kind; a language it does not know is one plain piece. */
export function highlight(code: string, language: string): CodePiece[] {
  const key = ALIASES[language] || language;
  const rules = RULES[key];
  if (!rules) return code ? [{ text: code, kind: '' }] : [];
  const pattern = patternFor(key, rules);
  const pieces: CodePiece[] = [];
  const add = (text: string, kind: CodePiece['kind']) => {
    if (!text) return;
    const last = pieces[pieces.length - 1];
    if (last && last.kind === kind) last.text += text;
    else pieces.push({ text, kind });
  };
  let last = 0;
  pattern.lastIndex = 0;
  for (let match = pattern.exec(code); match !== null; match = pattern.exec(code)) {
    if (!match[0]) {
      pattern.lastIndex++;
      continue;
    }
    add(code.slice(last, match.index), '');
    last = pattern.lastIndex;
    let kind: CodePiece['kind'] = match[1] ? 'c' : match[2] ? 's' : match[3] ? 'n' : match[4] ? 'v' : '';
    if (!kind) {
      const word = rules.anyCase ? match[5].toLowerCase() : match[5];
      if (rules.keywords.has(word)) kind = 'k';
      else if (key === 'ps' && /^[A-Z][a-z]+-[A-Z]\w*$/.test(match[5])) kind = 'f'; // a cmdlet: Verb-Noun
      else if (/^\s*\(/.test(code.slice(last, last + 40))) kind = 'f';
    }
    add(match[0], kind);
  }
  add(code.slice(last), '');
  return pieces;
}
