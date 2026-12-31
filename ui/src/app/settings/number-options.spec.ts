import { numberOptions } from './number-options';

describe('numberOptions', () => {
  it('keeps a number set by hand among the usual ones, in order', () => {
    const values = (now: number | null) => numberOptions([60, 300], now, (n) => n + ' s').map((option) => option.value);
    expect(values(null)).toEqual(['60', '300']);
    expect(values(300)).toEqual(['60', '300']);
    expect(values(90)).toEqual(['60', '90', '300']);
  });
});
