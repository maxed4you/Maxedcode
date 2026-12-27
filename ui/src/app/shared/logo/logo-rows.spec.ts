import { logoRows } from './logo-rows';

describe('logoRows', () => {
  it('draws "maxed" in four rows of equal width', () => {
    const rows = logoRows('maxed').map((pieces) => pieces.map((piece) => piece.text).join(''));
    expect(rows.length).toBe(4);
    expect(new Set(rows.map((row) => row.length)).size).toBe(1);
    expect(rows[1]).toBe('█▀█▀█ ▀▀▀█ ▀▄▄▀ █▀▀█ █▀▀█');
  });

  it('the fill inside a letter is its own dark piece', () => {
    const row = logoRows('m')[2];
    expect(row).toEqual([
      { text: '█', fill: false },
      { text: '█', fill: true },
      { text: '█', fill: false },
      { text: '█', fill: true },
      { text: '█', fill: false },
    ]);
  });
});
