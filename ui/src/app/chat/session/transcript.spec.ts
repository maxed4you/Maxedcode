import { SavedMessage } from './interfaces/saved-message';
import { transcriptEntries } from './transcript';

describe('transcriptEntries', () => {
  const asked: SavedMessage[] = [
    { role: 'user', text: 'do it' },
    { role: 'assistant', text: 'I found two ways.', calls: [{ id: 'q', name: 'ask_user', args: { question: 'Which?', options: ['a', 'b'] } }] },
    { role: 'tool', id: 'q', content: 'paused' },
  ] as SavedMessage[];
  const answerOf = (items: SavedMessage[]) => {
    const entry = transcriptEntries(items, null, false)[1];
    return entry.kind === 'answer' ? entry.answer : null;
  };

  it('a saved chat that ended on a question shows the text, the question and its options', () => {
    const answer = answerOf(asked)!;
    expect(answer.text()).toBe('I found two ways.\n\nWhich?');
    expect(answer.question()).toEqual(['a', 'b']);
  });

  it('once answered, the question stays as text and its buttons go', () => {
    const answer = answerOf([...asked, { role: 'user', text: 'a' }] as SavedMessage[])!;
    expect(answer.text()).toContain('Which?');
    expect(answer.question()).toEqual([]);
  });
});
