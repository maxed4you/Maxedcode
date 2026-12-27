import { SavedMessage } from '../../session/interfaces/saved-message';
import { traceTurns } from './trace-turns';

const ITEMS: SavedMessage[] = [
  { role: 'user', text: 'Fix the bug' },
  { role: 'assistant', text: '', calls: [{ id: 'a', name: 'grep', args: { pattern: 'divide' } }] },
  { role: 'tool', id: 'a', content: 'calc.py:3: def divide' },
  { role: 'assistant', text: 'Fixed.' },
  { role: 'user', text: 'Thanks' },
  { role: 'assistant', text: 'You are welcome.' },
];

describe('traceTurns', () => {
  it('a user message starts a turn', () => {
    const turns = traceTurns(ITEMS, '');
    expect(turns.map((turn) => [turn.number, turn.messages.length])).toEqual([
      [1, 4],
      [2, 2],
    ]);
  });

  it('a search keeps the messages that contain it, in calls and results too, case ignored', () => {
    const turns = traceTurns(ITEMS, 'DIVIDE');
    expect(turns).toEqual([{ number: 1, messages: [ITEMS[1], ITEMS[2]] }]);
  });

  it('a chat that starts without a user message still has a first turn', () => {
    expect(traceTurns([{ role: 'assistant', text: 'hi' }], '')).toEqual([{ number: 1, messages: [{ role: 'assistant', text: 'hi' }] }]);
  });
});
