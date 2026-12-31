import { AnswerState } from '../answer/answer-state';
import { ChatSession } from './chat-session';
import { TurnHooks } from './interfaces/turn-hooks';
import { TurnProgress } from './turn-progress';

function setUp() {
  const session = new ChatSession('new:1', null, '', '');
  const answer = new AnswerState(true);
  session.add({ kind: 'answer', answer });
  const heard: string[] = [];
  const hooks: TurnHooks = {
    named: (s) => heard.push('named ' + s.id()),
    approvalAsked: (_s, request) => heard.push('approval ' + request.tool),
    sideLine: (_s, line) => heard.push(line.type + ' ' + (line['question'] ?? line['text'])),
    messagesLeft: (_s, messages) => heard.push('left ' + messages.map((m) => m.text).join('|')),
  };
  const progress = new TurnProgress(session, answer, hooks, (key) => `[${key}]`, true);
  return { session, answer, progress, heard };
}

function step(content: string, calls: { id: string; name: string; args: object }[] = []) {
  return {
    type: 'assistant',
    usage: { prompt_tokens: 100, completion_tokens: 5 },
    model_ms: 40,
    message: {
      content,
      tool_calls: calls.map((c) => ({ id: c.id, function: { name: c.name, arguments: JSON.stringify(c.args) } })),
    },
  };
}

describe('TurnProgress', () => {
  it('follows a whole turn: named, a tool step, its result, the answer', () => {
    const { session, answer, progress, heard } = setUp();
    progress.apply({ type: 'session', id: 'app-42', cwd: 'C:\\work' });
    progress.apply({ type: 'delta', reasoning: 'look first' });
    progress.apply(step('', [{ id: 'c1', name: 'read_file', args: { path: 'a.py' } }]));
    progress.apply({ type: 'tool_result', id: 'c1', content: 'print(1)', ms: 12 });
    progress.apply({ type: 'delta', text: 'It prints 1.' });
    progress.apply(step('It prints 1.'));
    progress.apply({ type: 'result', result: 'It prints 1.', usage: { prompt_tokens: 150 }, timing: { gen_tokens: 10, gen_ms: 500 } });
    expect(session.id()).toBe('app-42');
    expect(heard).toEqual(['named app-42']);
    expect(answer.work().map((item) => item.kind)).toEqual(['reasoning', 'tool']);
    expect(answer.textSoFar.trim()).toBe('It prints 1.');
    expect(progress.gotResult).toBe(true);
    expect(progress.steps).toBe(2);
    expect(progress.usage).toEqual({ prompt_tokens: 150 });
    expect(session.items.map((m) => m.role)).toEqual(['assistant', 'tool', 'assistant']);
  });

  it('a retried step takes back what it streamed', () => {
    const { answer, progress } = setUp();
    progress.apply({ type: 'delta', text: 'half an ans' });
    progress.apply({ type: 'delta', reset: true });
    progress.apply({ type: 'delta', text: 'The answer.' });
    progress.apply(step('The answer.'));
    expect(answer.textSoFar.trim()).toBe('The answer.');
  });

  it('the step\'s final text replaces what was streamed (a tool call written as text)', () => {
    const { answer, progress } = setUp();
    progress.apply({ type: 'delta', text: '<tool_call>{"name":"grep"}</tool_call>' });
    progress.apply(step('', [{ id: 'g', name: 'grep', args: { pattern: 'x' } }]));
    expect(answer.textSoFar).toBe('');
    expect(answer.work().map((item) => item.kind)).toEqual(['tool']);
  });

  it('a message read mid-turn ends this answer and starts the next under it', () => {
    const { session, progress } = setUp();
    progress.apply(step('first part'));
    progress.apply({ type: 'steer', id: 's1', text: 'also do X' });
    expect(session.entries().map((entry) => entry.kind)).toEqual(['answer', 'user', 'answer']);
    expect(session.seenSteers.has('s1')).toBe(true);
    const first = session.entries()[0];
    expect(first.kind === 'answer' && first.answer.phase()).toBe('done');
  });

  it('messages the model never read go to the next turn', () => {
    const { progress, heard } = setUp();
    progress.apply({ type: 'steer_left', items: [{ id: 'a', text: 'one' }, { id: 'b', text: 'two' }] });
    expect(heard).toEqual(['left one\n\ntwo']);
  });

  it('an approval asks the user and is answered', () => {
    const { answer, progress, heard } = setUp();
    progress.apply({ type: 'approval', id: 'p1', tool: 'powershell', input: { command: 'rm x' } });
    progress.apply({ type: 'approval_result', id: 'p1', decision: 'deny' });
    expect(heard).toEqual(['approval powershell']);
    expect(answer.approvals()).toEqual([{ id: 'p1', tool: 'powershell', input: { command: 'rm x' }, decision: 'deny' }]);
  });

  it('a failed run without a result shows an error', () => {
    const { answer, progress } = setUp();
    progress.apply({ type: 'exit', code: 2, stderr: 'Traceback' });
    expect(answer.errors()).toEqual(['[failed] (2)\nTraceback']);
  });

  it('remembers the agent\'s question', () => {
    const { progress } = setUp();
    progress.apply(step('Which?', [{ id: 'q', name: 'ask_user', args: { question: 'Which?', options: ['a', 'b'] } }]));
    expect(progress.question).toEqual(['a', 'b']);
  });

  it('the text before a question is shown once, with the question after it', () => {
    const { answer, progress } = setUp();
    progress.apply(step('I found two ways.', [{ id: 'q', name: 'ask_user', args: { question: 'Which?', options: ['a', 'b'] } }]));
    progress.apply({ type: 'result', result: 'I found two ways.\n\nWhich?\n- a\n- b' });
    answer.ask(progress.question);
    answer.end();
    expect(answer.text()).toBe('I found two ways.\n\nWhich?');
    expect(answer.work().filter((item) => item.kind === 'reply')).toEqual([]);
  });
});
