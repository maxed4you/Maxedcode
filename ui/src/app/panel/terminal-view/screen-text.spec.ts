import { screenText } from './screen-text';

const buffer = (lines: [string, boolean][]) => ({
  length: lines.length,
  getLine: (n: number) => lines[n] && { isWrapped: lines[n][1], translateToString: (trim?: boolean) => (trim ? lines[n][0].trimEnd() : lines[n][0]) },
});

describe('screenText', () => {
  it('joins wrapped lines, drops the empty end and keeps the last lines', () => {
    const lines = buffer([['old', false], ['a long ', false], ['line  ', true], ['', false], ['PS> ', false], ['', false]]);
    expect(screenText(lines)).toBe('old\na long line\n\nPS>');
    expect(screenText(lines, 1)).toBe('PS>');
  });
});
