import { AnswerState } from './answer-state';
import { HelperLog } from './helper-log';
import { ToolStep } from './tool-step';

function call(id: string, name: string, args: object) {
  return { id, name, args: JSON.stringify(args) };
}

describe('AnswerState', () => {
  it('shows streamed text and reasoning, the reasoning as one work item', async () => {
    const answer = new AnswerState(false);
    answer.addReasoning('think ');
    answer.addReasoning('more');
    answer.addText('Hel');
    answer.addText('lo');
    expect(answer.work().length).toBe(1);
    const reasoning = answer.work()[0];
    expect(reasoning.kind === 'reasoning' && reasoning.text()).toBe('think more');
    expect(answer.text()).toBe('');                                 // streamed text is drawn once per frame
    await new Promise((frame) => requestAnimationFrame(frame));
    expect(answer.text()).toBe('Hello');
  });

  it('a step streamed again takes back only what came after the last boundary', () => {
    const answer = new AnswerState(false);
    answer.addText('kept. ');
    answer.addReasoning('old thought');
    answer.boundary();
    answer.addText('dropped');
    answer.addReasoning('dropped thought');
    answer.reset();
    expect(answer.text()).toBe('kept. ');
    expect(answer.work().length).toBe(1);
  });

  it('text written before tool calls becomes a reply in the work, not the answer', () => {
    const answer = new AnswerState(false);
    answer.addText('Let me look.');
    answer.addCalls([call('c1', 'read_file', { path: 'a.py' })]);
    expect(answer.text()).toBe('');
    expect(answer.work().map((item) => item.kind)).toEqual(['reply', 'tool']);
  });

  it('a tool result finishes its step; a failure and an exit code are told apart', () => {
    const answer = new AnswerState(true);
    answer.addCalls([call('c1', 'powershell', { command: 'dir' }), call('c2', 'powershell', { command: 'bad' })]);
    answer.toolResult('c1', '\x1b[32mok\x1b[0m', 120);
    answer.toolResult('c2', 'Process exited with code 3', 50);
    const [first, second] = answer.work().map((item) => (item.kind === 'tool' ? item.step : null));
    expect(first!.result()).toBe('ok');
    expect(first!.failed()).toBe(false);
    expect(first!.milliseconds()).toBe(120);
    expect(second!.failed()).toBe(true);
    expect(second!.exitCode()).toBe('3');
  });

  it('lists the files the edits changed, not those of failed edits', () => {
    const answer = new AnswerState(false);
    answer.addCalls([
      call('e1', 'edit_file', { path: 'C:\\a.py', old_text: 'x', new_text: 'y\nz' }),
      call('e2', 'write_file', { path: 'C:\\A.py', content: 'q' }),
      call('e3', 'write_file', { path: 'C:\\b.py', content: 'q' }),
    ]);
    answer.toolResult('e1', 'done');
    answer.toolResult('e2', 'done');
    answer.toolResult('e3', 'Error: protected path');
    expect(answer.changedFiles()).toEqual([{ path: 'C:\\a.py', added: 3, removed: 1 }]);
  });

  it('the agent\'s question: the options become buttons and leave the text', () => {
    const answer = new AnswerState(false);
    answer.addText('Which one?\n- red\n- blue');
    answer.ask(['red', 'blue']);
    expect(answer.text()).toBe('Which one?');
    expect(answer.question()).toEqual(['red', 'blue']);
  });

  it('ending marks the steps without a result and may fold the work', () => {
    const answer = new AnswerState(true);
    answer.addCalls([call('c1', 'grep', { pattern: 'x' })]);
    answer.end({ stopped: true, foldWhenDone: true, usage: { prompt_tokens: 10 } });
    const step = answer.work()[0];
    expect(step.kind === 'tool' && step.step.unfinished()).toBe(true);
    expect(answer.phase()).toBe('stopped');
    expect(answer.open()).toBe(false);
    expect(answer.usage()).toEqual({ prompt_tokens: 10 });
  });

  it('a helper\'s lines go to the helper still at work', () => {
    const answer = new AnswerState(true);
    answer.addCalls([call('h1', 'subagent', { task: 'look' })]);
    answer.child({ text: 'step 2 · read_file a.py → thinking' });
    answer.child({ think: 'hmm', step: 2 });
    const helper = answer.step('h1')!;
    expect(helper.childLine()).toBe('step 2 · read_file a.py → thinking');
    expect(helper.helperLog!.steps()).toEqual([{ step: 2, acts: ['read_file a.py'], think: 'hmm', open: false }]);
  });
});

describe('ToolStep', () => {
  it('an edit knows its lines and their count', () => {
    const step = new ToolStep({ id: 'x', name: 'edit_file', args: { path: 'a.py', old_text: 'a', new_text: 'b' } }, null);
    expect(step.edit).toEqual([['-', 'a'], ['+', 'b']]);
    expect(step.changes()).toEqual({ added: 1, removed: 1 });
  });

  it('a step maxedcode did not run is told apart', () => {
    const step = new ToolStep({ id: 'x', name: 'powershell', args: { command: 'rm -r C:\\' } }, null);
    step.finish('Error: NOT run - dangerous command');
    expect(step.notRun()).toBe(true);
  });
});

describe('HelperLog', () => {
  it('keeps each step\'s acts once, in step order', () => {
    const log = new HelperLog();
    log.addAct('step 2 · click');
    log.addAct('step 1 · open');
    log.addAct('step 2 · click');
    log.addAct('step 2 · thinking');
    expect(log.steps().map((step) => [step.step, step.acts])).toEqual([[1, ['open']], [2, ['click']]]);
    expect(log.lastStep()).toBe(2);
  });
});
