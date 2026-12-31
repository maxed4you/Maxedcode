import { stepNumber } from './step-number';

describe('stepNumber', () => {
  it('steps without the tail of fractions and stops at the limits', () => {
    expect(stepNumber(0.2, 0.1, 0, 2)).toBe(0.3);
    expect(stepNumber(0.05, -0.1, 0, 2)).toBe(0);
    expect(stepNumber(1.95, 0.1, 0, 2)).toBe(2);
    expect(stepNumber(20, 5, 0, 200)).toBe(25);
  });
});
