import { AnswerState } from '../answer/answer-state';
import { ApprovalRequest } from '../answer/interfaces/approval-request';
import { TokenUsage } from '../answer/interfaces/token-usage';
import { ToolCall } from '../answer/interfaces/tool-call';
import { parseArgs } from '../answer/step-info';
import { ChatSession } from './chat-session';
import { TurnHooks } from './interfaces/turn-hooks';
import { TurnLine } from './interfaces/turn-line';
import { TurnTiming } from './interfaces/turn-timing';

/** A tool call as the model's message has it (OpenAI's format). */
interface ModelCall {
  id: string;
  function?: { name?: string; arguments?: string };
}

/**
 * One running turn of a chat: each line of its stream (maxedcode's stream-json) goes into the chat's view and
 * messages as it comes. What the window must do besides (name the chat, ring for an approval ...) goes to the hooks.
 * When the turn ends, Turns reads what it learnt: the result, the tokens, the speed, the agent's question.
 */
export class TurnProgress {
  /** The answer being written now (a message read mid-turn starts a new one). */
  answer: AnswerState;
  /** The number of this turn among the chat's turns. */
  turn: number;
  gotResult = false;
  usage: TokenUsage | null = null;
  timing: TurnTiming | null = null;
  steps = 0;
  /** The options of the agent's question (ask_user), if it asked one. */
  question: string[] = [];
  private streamed = false;

  constructor(
    private readonly session: ChatSession,
    answer: AnswerState,
    private readonly hooks: TurnHooks,
    /** The window's texts (Language.text), for the errors it shows. */
    private readonly text: (key: string) => string,
    private readonly foldWhenDone: boolean,
  ) {
    this.answer = answer;
    this.turn = session.countTurns().turns;
  }

  apply(line: TurnLine): void {
    switch (line.type) {
      case 'session':
        return this.named(String(line['id'] ?? ''), String(line['cwd'] ?? ''));
      case 'delta':
        return this.delta(line);
      case 'ultra':
        if (line['text']) this.answer.addReasoning(String(line['text']) + '\n');
        return;
      case 'notice':
        if (line['kind'] === 'trust' && line['folder']) {
          this.answer.askTrust({ folder: String(line['folder']), keys: (line['keys'] as string[]) ?? [] });
        } else this.answer.addNotice(String(line['kind'] ?? ''), String(line['text'] ?? ''));
        return;
      case 'assistant':
        return this.modelStep(line);
      case 'steer':
        return this.messageRead(line);
      case 'steer_left':
        return this.messagesLeft((line['items'] as { id: string; text: string; shown?: string }[]) ?? []);
      case 'approval':
        return this.approval(line);
      case 'approval_result':
        this.answer.approvalAnswered(String(line['id']), line['decision'] as ApprovalRequest['decision']);
        return;
      case 'child':
        this.answer.child(line as { think?: string; step?: number; text?: string });
        return;
      case 'tool_result':
        return this.toolResult(String(line['id'] ?? ''), String(line['content'] ?? ''), Number(line['ms']) || 0);
      case 'btw_start':
      case 'btw_delta':
      case 'btw':
        this.hooks.sideLine(this.session, line);
        return;
      case 'result':
        return this.result(line);
      case 'exit':
        return this.exited(Number(line['code']) || 0, String(line['stderr'] ?? ''));
    }
  }

  private named(id: string, cwd: string): void {
    if (this.session.id() || !id) return;
    this.session.id.set(id);
    this.session.cwd.set(cwd);
    this.hooks.named(this.session);
  }

  private delta(line: TurnLine): void {
    if (line['reset']) {
      this.answer.reset();
      this.streamed = false;
      return;
    }
    if (line['reasoning']) this.answer.addReasoning(String(line['reasoning']));
    if (line['text']) {
      this.streamed = true;
      this.answer.addText(String(line['text']));
    }
  }

  /** One model step ended: its final text replaces what was streamed (a tool call written as text was shown live). */
  private modelStep(line: TurnLine): void {
    const message = (line['message'] ?? {}) as { content?: string; reasoning_content?: string; tool_calls?: ModelCall[] };
    this.steps++;
    this.usage = (line['usage'] as TokenUsage) ?? this.usage;
    this.session.stats.set({ turns: this.turn, steps: this.steps, usage: this.usage });
    const calls: ToolCall[] = (message.tool_calls ?? []).map((call) => ({
      id: call.id,
      name: call.function?.name ?? '',
      args: call.function?.arguments ?? '{}',
    }));
    this.session.items.push({
      role: 'assistant',
      text: String(message.content ?? ''),
      reasoning: message.reasoning_content ?? '',
      ms: Number(line['model_ms']) || 0,
      calls,
    });
    const said = String(message.content ?? '').replace(/<think>[\s\S]*?<\/think>/g, '');
    if (this.streamed) this.answer.replaceStepText(said);
    else this.answer.addText(said);
    this.streamed = false;
    for (const call of calls) {
      if (call.name === 'ask_user') {
        const options = parseArgs(call.args)['options'];
        this.question = Array.isArray(options) ? options.map(String) : [];
      }
    }
    if (calls.length) this.answer.addCalls(calls);
    else {
      if (this.answer.textSoFar && !this.answer.textSoFar.endsWith('\n\n')) this.answer.addText('\n\n');
      this.answer.boundary();
    }
  }

  /** The model read a message sent during the turn: it goes into the chat here, and what follows answers it. */
  private messageRead(line: TurnLine): void {
    const id = String(line['id'] ?? '');
    this.session.seenSteers.add(id);
    this.session.steers.update((all) => all.filter((message) => message.id !== id));
    if (line['denied']) {
      this.answer.addNotice('hook', `${line['denied']}: ${line['text']}`);
      return;
    }
    this.answer.turn = this.turn;
    this.answer.end({ foldWhenDone: this.foldWhenDone });
    this.session.times = this.session.times ?? {};
    this.session.times.turns = { ...this.session.times.turns, [this.turn]: { ms: this.answer.milliseconds() } };
    this.turn++;
    const text = String(line['text'] ?? '');
    this.session.add({ kind: 'user', text, time: Date.now() });
    this.session.items.push({ role: 'user', text });
    this.answer = new AnswerState(true);
    this.session.add({ kind: 'answer', answer: this.answer });
    this.streamed = false;
    this.question = [];
    this.steps = 0;
  }

  private messagesLeft(items: { id: string; text: string; shown?: string }[]): void {
    items.forEach((item) => this.session.seenSteers.add(item.id));
    this.session.steers.set([]);
    if (!items.length) return;
    this.hooks.messagesLeft(this.session, [
      { text: items.map((item) => item.text).join('\n\n'), shown: items.map((item) => item.shown ?? item.text).join('\n\n') },
    ]);
  }

  private approval(line: TurnLine): void {
    const request = { id: String(line['id'] ?? ''), tool: String(line['tool'] ?? ''), input: parseArgs(line['input']) };
    this.answer.askApproval(request);
    this.hooks.approvalAsked(this.session, request);
  }

  private toolResult(id: string, content: string, milliseconds: number): void {
    this.answer.toolResult(id, content, milliseconds);
    this.session.items.push({ role: 'tool', id, content, ms: milliseconds });
  }

  private result(line: TurnLine): void {
    this.gotResult = true;
    this.usage = (line['usage'] as TokenUsage) ?? this.usage;
    this.timing = (line['timing'] as TurnTiming) ?? null;
    const answer = String(line['result'] ?? '').trim();
    const shown = this.answer.textSoFar.trim();
    if (!answer || shown.includes(answer)) return;
    // a turn that ends on a question: the result is the text shown already with the question after it
    if (shown && answer.startsWith(shown)) this.answer.addText(answer.slice(shown.length));
    else this.answer.addText((shown ? '\n\n' : '') + answer);
  }

  private exited(code: number, stderr: string): void {
    if (code && !this.gotResult && !this.session.stopping) {
      this.answer.addError(`${this.text('failed')} (${code})` + (stderr ? '\n' + stderr : ''));
    }
  }
}
