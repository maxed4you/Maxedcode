import { AnswerState } from '../answer/answer-state';
import { parseArgs } from '../answer/step-info';
import { ChatEntry } from './interfaces/chat-entry';
import { ChatTimes } from './interfaces/chat-times';
import { SavedMessage } from './interfaces/saved-message';

/**
 * A saved chat as its view shows it: each user message, then one answer for all the model's steps and tool results
 * that follow it, with the times the chat kept. When the chat ended on the agent's question, its last answer shows
 * the question's options.
 */
export function transcriptEntries(items: SavedMessage[], times: ChatTimes | null, foldWhenDone: boolean): ChatEntry[] {
  const entries: ChatEntry[] = [];
  const turnTimes = times?.turns ?? {};
  let answer: AnswerState | null = null;
  let last: AnswerState | null = null;
  let turn = 0;
  let step = 0;
  let question: string[] = [];

  const closeAnswer = () => {
    if (!answer) return;
    answer.turn = turn;
    answer.endSaved(turnTimes[turn]?.ms ?? 0, foldWhenDone);
    last = answer;
    answer = null;
  };

  for (const message of items) {
    if (message.role === 'user') {
      closeAnswer();
      question = []; // a later message answered the question
      if (!message.local) turn++;
      step = 0;
      entries.push({ kind: 'user', text: message.text ?? '', time: null });
    } else if (message.role === 'assistant') {
      if (!answer) {
        answer = new AnswerState(false);
        entries.push({ kind: 'answer', answer });
      }
      if (!message.ms) message.ms = turnTimes[turn]?.model?.[step] ?? 0; // the trace view shows it
      step++;
      if (message.reasoning) answer.addReasoning(message.reasoning);
      if (message.text) answer.addText((answer.textSoFar && !answer.textSoFar.endsWith('\n') ? '\n\n' : '') + message.text);
      const calls = message.calls ?? [];
      for (const call of calls) {
        if (call.name === 'ask_user') question = optionsOf(call.args);
      }
      if (calls.length) {
        answer.addCalls(calls);
        for (const call of calls) replayHelper(answer, call.id, times);
        for (const call of calls) if (call.name === 'ask_user') addQuestion(answer, call.args);
      } else answer.boundary();
    } else if (message.role === 'tool' && answer) {
      answer.toolResult(message.id ?? '', message.content ?? '', message.ms || times?.tools?.[message.id ?? ''] || 0);
    }
  }
  closeAnswer();
  if (question.length && last) (last as AnswerState).ask(question);
  return entries;
}

/** The question itself, after the text written before it: the turn's result, which a saved chat does not keep. */
function addQuestion(answer: AnswerState, args: unknown): void {
  const question = String(parseArgs(args)['question'] ?? '').trim();
  const shown = answer.textSoFar.trim();
  if (question && !shown.includes(question)) answer.addText((shown ? '\n\n' : '') + question);
}

function optionsOf(args: unknown): string[] {
  const options = parseArgs(args)['options'];
  return Array.isArray(options) ? options.map(String) : [];
}

/** A helper's timeline, as the chat kept it. */
function replayHelper(answer: AnswerState, callId: string, times: ChatTimes | null): void {
  const log = answer.step(callId)?.helperLog;
  if (!log) return;
  for (const act of times?.acts?.[callId] ?? []) log.addAct(act);
  for (const [step, text] of times?.think?.[callId] ?? []) log.addThink(step, text);
}
