import { quoteSource } from './quote-source';

function select(root: HTMLElement, start: number, end: number): Range {
  const range = document.createRange();
  range.setStart(root.firstChild!, start);
  range.setEnd(root.firstChild!, end);
  return range;
}

describe('quoteSource', () => {
  it('names the file and the lines of a source text', () => {
    const pre = document.createElement('pre');
    pre.dataset['quote'] = 'C:\\a.py';
    pre.textContent = 'one\ntwo\nthree\n';
    expect(quoteSource(select(pre, 4, 7))).toBe('C:\\a.py:2');
    expect(quoteSource(select(pre, 4, 14))).toBe('C:\\a.py:2-3');
  });

  it('names only the file of a drawn one, and nothing in the chat', () => {
    const drawn = document.createElement('div');
    drawn.textContent = 'text';
    expect(quoteSource(select(drawn, 0, 4))).toBe('');
    drawn.dataset['quote'] = 'C:\\a.md';
    expect(quoteSource(select(drawn, 0, 4))).toBe('C:\\a.md');
  });
});
