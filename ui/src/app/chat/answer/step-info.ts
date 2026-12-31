// What a tool step shows, worked out from the call and its result. Pure functions: tested in step-info.spec.ts.
import { DiffLine } from './interfaces/diff-line';
import { ToolArgs } from './interfaces/tool-args';

export function parseArgs(args: unknown): ToolArgs {
  if (args && typeof args === 'object') return args as ToolArgs;
  try {
    const parsed = JSON.parse(String(args || '{}'));
    return parsed && typeof parsed === 'object' ? parsed : { _raw: String(args) };
  } catch {
    return { _raw: String(args) };
  }
}

/** The icon of each tool's step. */
const TOOL_ICONS: Record<string, string> = {
  grep: 'search', glob: 'search', read_file: 'file', edit_file: 'pencil', patch: 'pencil', apply_diff: 'pencil',
  write_file: 'pencil', powershell: 'terminal', bash: 'terminal', py_run: 'terminal', code_mode: 'terminal',
  web_search: 'globe', fetch_url: 'globe', browser: 'globe', computer: 'monitor', todo_write: 'list', subagent: 'branch', agent_chat: 'chat',
  remember: 'brain', skill: 'brain', ask_user: 'list', py_source: 'file', tool_search: 'search', bg_output: 'terminal',
  bg_kill: 'terminal', cloud_code: 'globe', exit_plan_mode: 'list', finish: 'check',
};

/** Tools said in the present while they run ("Writing a file"): the past ("Wrote a file") only once it worked. */
const SAID_WHILE_RUNNING = new Set(['write_file', 'edit_file', 'patch', 'apply_diff', 'py_run', 'bg_kill', 'read_file', 'fetch_url']);

export function toolIcon(name: string): string {
  return TOOL_ICONS[name] ?? (name.startsWith('mcp__') ? 'globe' : 'terminal');
}

/**
 * The texts.csv key of a tool's name in the step's head ("tool.read_file", "toolNow.read_file" while it runs),
 * or null for a tool that has none (an MCP tool shows its own name).
 */
export function toolTextKey(name: string, running: boolean): string | null {
  if (running && SAID_WHILE_RUNNING.has(name)) return 'toolNow.' + name;
  return name in TOOL_ICONS ? 'tool.' + name : null;
}

/** An MCP tool's own name for the head: "mcp__server__tool" -> "server · tool". */
export function plainToolName(name: string): string {
  return name.startsWith('mcp__') ? name.replace(/^mcp__/, '').replace(/__/g, ' · ') : name;
}

const SUMMARY_KEYS = ['command', 'pattern', 'query', 'url', 'path', 'file_path', 'prompt', 'task', 'name', 'note', 'id', 'code'];

const DESK_KEYS = ['control', 'ref', 'name', 'keys', 'text', 'level', 'window'];

/** A desktop call as "open Calculator → click Five": each step's action and what it is about. */
function deskSteps(a: ToolArgs): string {
  const steps = Array.isArray(a['steps']) ? (a['steps'] as (ToolArgs | null)[]) : [a];
  return steps
    .map((step) => [step?.['do'], DESK_KEYS.map((key) => step?.[key]).find((value) => value !== undefined && value !== '')])
    .map((parts) => parts.filter((part) => part !== undefined).join(' '))
    .join(' → ')
    .replace(/\s+/g, ' ');
}

/** What a step is about, in one short line: its command, pattern, path ... */
export function argSummary(name: string, args: unknown): string {
  const a = parseArgs(args);
  if (name === 'todo_write' && Array.isArray(a['todos'])) {
    const todos = a['todos'] as { status?: string; content?: string }[];
    const done = todos.filter((x) => x?.status === 'done').length;
    const current = todos.find((x) => x?.status === 'in_progress');
    return `${done}/${todos.length}` + (current ? ' · ' + String(current.content ?? '') : '');
  }
  if (name === 'computer') return deskSteps(a).slice(0, 200);
  for (const key of SUMMARY_KEYS) {
    const value = a[key];
    if (typeof value === 'string' && value.trim()) return value.replace(/\s+/g, ' ').slice(0, 200);
  }
  if (a._raw) return a._raw.slice(0, 200);
  const json = JSON.stringify(a);
  return json === '{}' ? '' : json.slice(0, 200);
}

/** The arguments to show in full: a command or code as it is, anything else as JSON. */
export function prettyArgs(args: unknown): string {
  const a = parseArgs(args);
  if (typeof a['command'] === 'string' && Object.keys(a).length <= 3) return a['command'];
  if (typeof a['code'] === 'string') return a['code'];
  return a._raw ?? JSON.stringify(a, null, 2);
}

// A failed step, told apart the way maxedcode does it (config._STEP_ERROR), plus PowerShell's "exited with code N".
// The word "Ошибка" is matched because tools may answer in Russian: it is a pattern, not a text of the window.
const STEP_ERROR =
  /^\s*(Error|Tool error|Not executed|Interrupted|The user rejected|Ошибка|blocked|refused)|exit(?:ed with)? code [1-9]|Traceback \(most recent/i;

/** A step's result says it failed. Notes before a result ("[Arguments normalized: ...]") are not its start. */
export function stepFailed(result: string): boolean {
  return STEP_ERROR.test(String(result || '').replace(/^(\s*\[[^\n]*\]\s*(\n|$))+/, '').slice(0, 2000));
}

/** The exit code a result names ("exited with code 2"), or null. */
export function exitCode(result: string): string | null {
  const found = String(result).match(/exit(?:ed with)? code (-?\d+)/i);
  return found && found[1] !== '0' ? found[1] : null;
}

// terminal colour codes are made of control characters
// eslint-disable-next-line no-control-regex
const ANSI = /\x1b\[[0-9;?]*[A-Za-z]|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b[()][A-Z0-9]/g;

/** A terminal's colour codes taken out of a result. */
export function withoutAnsi(text: string): string {
  return String(text ?? '').replace(ANSI, '');
}

// ---------- the change an edit makes ----------

/** A file's lines: the newline that ends the last line does not start one more. */
export function textLines(text: unknown): string[] {
  const s = String(text ?? '').replace(/\r\n/g, '\n');
  return s ? s.replace(/\n$/, '').split('\n') : [];
}

const LARGEST_EXACT_DIFF = 160_000; // old lines x new lines: beyond it the middle is shown as removed, then added

/** A line diff: the common head and tail cut to two lines each, the middle by the longest common subsequence. */
export function diffLines(oldText: unknown, newText: unknown): DiffLine[] {
  const a = textLines(oldText);
  const b = textLines(newText);
  let head = 0;
  let tail = 0;
  while (head < a.length && head < b.length && a[head] === b[head]) head++;
  while (tail < a.length - head && tail < b.length - head && a[a.length - 1 - tail] === b[b.length - 1 - tail]) tail++;
  const oldMiddle = a.slice(head, a.length - tail);
  const newMiddle = b.slice(head, b.length - tail);
  const out: DiffLine[] = a.slice(Math.max(0, head - 2), head).map((line) => [' ', line]);
  if (oldMiddle.length * newMiddle.length <= LARGEST_EXACT_DIFF) out.push(...exactDiff(oldMiddle, newMiddle));
  else out.push(...oldMiddle.map((line): DiffLine => ['-', line]), ...newMiddle.map((line): DiffLine => ['+', line]));
  out.push(...b.slice(b.length - tail, b.length - tail + 2).map((line): DiffLine => [' ', line]));
  return out;
}

function exactDiff(a: string[], b: string[]): DiffLine[] {
  const n = a.length;
  const m = b.length;
  const common: Uint16Array[] = Array.from({ length: n + 1 }, () => new Uint16Array(m + 1));
  for (let i = n - 1; i >= 0; i--) {
    for (let j = m - 1; j >= 0; j--) {
      common[i][j] = a[i] === b[j] ? common[i + 1][j + 1] + 1 : Math.max(common[i + 1][j], common[i][j + 1]);
    }
  }
  const out: DiffLine[] = [];
  let i = 0;
  let j = 0;
  while (i < n && j < m) {
    if (a[i] === b[j]) {
      out.push([' ', a[i]]);
      i++;
      j++;
    } else if (common[i + 1][j] >= common[i][j + 1]) out.push(['-', a[i++]]);
    else out.push(['+', b[j++]]);
  }
  while (i < n) out.push(['-', a[i++]]);
  while (j < m) out.push(['+', b[j++]]);
  return out;
}

/** The lines an edit tool's call changes (maxedcode applied exactly this call). */
export function editLines(name: string, args: ToolArgs): DiffLine[] {
  if (name === 'edit_file') return diffLines(args['old_text'], args['new_text']);
  if (name === 'write_file') return textLines(args['content']).map((line) => ['+', line]);
  if (name === 'patch') {
    const blocks = Array.isArray(args['blocks']) ? (args['blocks'] as { old_text?: string; new_text?: string }[]) : [];
    return blocks.flatMap((block, k): DiffLine[] => [
      ...(k ? [['@', '…'] as DiffLine] : []),
      ...diffLines(block?.old_text, block?.new_text),
    ]);
  }
  if (name === 'apply_diff') {
    return String(args['diff'] ?? '')
      .replace(/\r\n/g, '\n')
      .split('\n')
      .filter((line) => !/^(---|\+\+\+) /.test(line))
      .map((line): DiffLine => (/^@@/.test(line) ? ['@', line] : /^[+-]/.test(line) ? [line[0] as '+' | '-', line.slice(1)] : [' ', line.replace(/^ /, '')]));
  }
  return [];
}

/** How many lines a change adds and removes. */
export function changeCount(lines: DiffLine[]): { added: number; removed: number } {
  return {
    added: lines.filter(([kind]) => kind === '+').length,
    removed: lines.filter(([kind]) => kind === '-').length,
  };
}

/** A result that is a unified diff, line by line for colouring; null when it is not one. */
export function resultDiff(text: string): { kind: 'add' | 'del' | 'hunk' | ''; line: string }[] | null {
  if (!/^@@/m.test(text)) return null;
  return text.split('\n').map((line) => ({
    kind: /^@@/.test(line) ? 'hunk' : /^\+(?!\+\+)/.test(line) ? 'add' : /^-(?!--)/.test(line) ? 'del' : '',
    line,
  }));
}
