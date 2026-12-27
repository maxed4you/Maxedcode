import { joinWords } from './join-words';

describe('joinWords', () => {
  it('puts a space between a text and new words, unless there is one', () => {
    expect(joinWords('fix', 'the test')).toBe('fix the test');
    expect(joinWords('fix ', 'the test')).toBe('fix the test');
    expect(joinWords('', 'the test')).toBe('the test');
  });
});
