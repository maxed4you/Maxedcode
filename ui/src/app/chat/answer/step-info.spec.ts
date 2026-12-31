import { argSummary, diffLines, editLines, exitCode, parseArgs, prettyArgs, resultDiff, stepFailed, textLines, toolTextKey, withoutAnsi } from './step-info';

describe('step info', () => {
  it('parses arguments given as JSON text or as an object', () => {
    expect(parseArgs('{"path": "a.py"}')).toEqual({ path: 'a.py' });
    expect(parseArgs({ path: 'b.py' })).toEqual({ path: 'b.py' });
    expect(parseArgs('not json')).toEqual({ _raw: 'not json' });
  });

  it('sums a step up by its most telling argument', () => {
    expect(argSummary('powershell', { command: 'Get-ChildItem\n  -Recurse' })).toBe('Get-ChildItem -Recurse');
    expect(argSummary('todo_write', { todos: [{ status: 'done' }, { status: 'in_progress', content: 'tests' }, {}] })).toBe('1/3 · tests');
    expect(argSummary('x', {})).toBe('');
    expect(argSummary('computer', { do: 'volume', level: 30 })).toBe('volume 30');
    const steps = [{ do: 'open', name: 'Calculator' }, { do: 'click', control: 'Five' }, { do: 'read' }];
    expect(argSummary('computer', { do: 'steps', steps })).toBe('open Calculator → click Five → read');
    expect(prettyArgs({ command: 'dir', timeout: 5 })).toBe('dir');
  });

  it('names a tool in the present while it runs and in the past when done', () => {
    expect(toolTextKey('write_file', true)).toBe('toolNow.write_file');
    expect(toolTextKey('write_file', false)).toBe('tool.write_file');
    expect(toolTextKey('grep', true)).toBe('tool.grep');
    expect(toolTextKey('mcp__git__log', false)).toBeNull();
  });

  it('tells a failed step by its result', () => {
    expect(stepFailed('Error: no such file')).toBe(true);
    expect(stepFailed('[Arguments normalized: x]\nError: plan mode')).toBe(true);
    expect(stepFailed('Process exited with code 2')).toBe(true);
    expect(stepFailed('ok, exited with code 0')).toBe(false);
    expect(stepFailed('Traceback (most recent call last):')).toBe(true);
    // the same cases as config.step_failed in Python (agent/tests/test_ui_walkthrough.py): a refused step that
    // starts with a note was shown as a success once
    const cases: [string, boolean][] = [
      ["[Arguments normalized: path: 'hello.txt' -> 'C:\\\\x...']\nError: plan mode is read-only; describe it", true],
      ['Wrote 2 lines to hello.txt', false],
      ['[note]\n[x]\nError: y', true],
      ['[Arguments normalized: a]\nWrote 3 lines', false],
      ['[1, 2, 3]', false],
      ['Error: no', true],
      ['Tool error: x', true],
      ['exit code 1', true],
      ['', false],
    ];
    for (const [result, failed] of cases) expect(stepFailed(result), result).toBe(failed);
    expect(exitCode('exited with code 3')).toBe('3');
    expect(exitCode('exited with code 0')).toBeNull();
  });

  it('takes terminal colour codes out', () => {
    expect(withoutAnsi('\x1b[31mred\x1b[0m')).toBe('red');
  });

  it('diffs lines: common head and tail cut to two lines', () => {
    const before = 'a\nb\nc\nd\ne\nf';
    const after = 'a\nb\nc\nX\ne\nf';
    expect(diffLines(before, after)).toEqual([[' ', 'b'], [' ', 'c'], ['-', 'd'], ['+', 'X'], [' ', 'e'], [' ', 'f']]);
    expect(textLines('one\ntwo\n')).toEqual(['one', 'two']);
  });

  it('shows what each edit tool changes', () => {
    expect(editLines('write_file', { content: 'x\ny' })).toEqual([['+', 'x'], ['+', 'y']]);
    expect(editLines('patch', { blocks: [{ old_text: 'a', new_text: 'b' }, { old_text: 'c', new_text: 'd' }] })).toEqual([
      ['-', 'a'], ['+', 'b'], ['@', '…'], ['-', 'c'], ['+', 'd'],
    ]);
    expect(editLines('apply_diff', { diff: '--- a\n+++ b\n@@ -1 +1 @@\n-old\n+new\n same' })).toEqual([
      ['@', '@@ -1 +1 @@'], ['-', 'old'], ['+', 'new'], [' ', 'same'],
    ]);
  });

  it('colours a result only when it is a unified diff', () => {
    expect(resultDiff('plain')).toBeNull();
    expect(resultDiff('@@ -1 @@\n+a\n-b')!.map((x) => x.kind)).toEqual(['hunk', 'add', 'del']);
  });
});
