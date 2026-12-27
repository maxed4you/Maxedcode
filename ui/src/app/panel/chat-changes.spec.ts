import { AnswerState } from '../chat/answer/answer-state';
import { chatChanges } from './chat-changes';

describe('chatChanges', () => {
  function answerWithEdit(path: string, oldText: string, newText: string, result = 'ok'): AnswerState {
    const answer = new AnswerState(false);
    const id = 'c' + path + newText;
    answer.addCalls([{ id, name: 'edit_file', args: { path, old_text: oldText, new_text: newText } }]);
    answer.toolResult(id, result, 5);
    return answer;
  }

  it('gathers every edit of a file, in the order the files were changed', () => {
    const changes = chatChanges([
      { kind: 'answer', answer: answerWithEdit('C:\\w\\a.py', 'x = 1', 'x = 2') },
      { kind: 'user', text: 'more', time: null },
      { kind: 'answer', answer: answerWithEdit('C:\\w\\b.py', '', 'y = 1') },
      { kind: 'answer', answer: answerWithEdit('C:\\w\\A.py', 'z', 'z\nw') },
    ]);
    expect(changes.map((file) => file.path)).toEqual(['C:\\w\\a.py', 'C:\\w\\b.py']);
    expect(changes[0].edits.length).toBe(2);
    expect(changes[0].added).toBeGreaterThan(0);
  });

  it('leaves out an edit that failed', () => {
    expect(chatChanges([{ kind: 'answer', answer: answerWithEdit('C:\\w\\a.py', 'x', 'y', 'Error: not found') }])).toEqual([]);
  });
});
