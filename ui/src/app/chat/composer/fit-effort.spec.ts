import { fitEffort } from './fit-effort';

describe('fitEffort', () => {
  it('a level the model has stays', () => {
    expect(fitEffort('high', ['off', 'low', 'medium', 'high'])).toBe('high');
  });

  it('a level it lacks becomes the next deeper one', () => {
    expect(fitEffort('medium', ['off', 'low', 'high', 'max'])).toBe('high');
  });

  it('deeper than all it has: its deepest real level', () => {
    expect(fitEffort('max', ['off', 'low', 'medium', 'ultra'])).toBe('medium');
  });

  it('off on a model that cannot turn thinking off: its first level', () => {
    expect(fitEffort('off', ['on'])).toBe('on');
  });

  it('nothing wanted, or a word it does not know, is left as it is', () => {
    expect(fitEffort('', ['low'])).toBe('');
    expect(fitEffort('turbo', ['low'])).toBe('turbo');
  });
});
