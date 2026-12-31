import { computed, signal } from '@angular/core';
import { AnswerPhase } from './interfaces/answer-phase';
import { ApprovalRequest } from './interfaces/approval-request';
import { ChangedFile } from './interfaces/changed-file';
import { TokenUsage } from './interfaces/token-usage';
import { ToolCall } from './interfaces/tool-call';
import { TrustRequest } from './interfaces/trust-request';
import { WorkItem } from './interfaces/work-item';
import { ToolStep } from './tool-step';

/** What end() is told. */
interface Ending {
  usage?: TokenUsage | null;
  stopped?: boolean;
  /** Settings -> Chat: a finished answer folds its work list. */
  foldWhenDone?: boolean;
}

/**
 * One answer of maxedcode: its work (reasoning, tool steps, replies between them, notes of the run) and its text,
 * plus what it asks of the user (approvals, a question, trusting a folder). A running turn's lines change it as they
 * come (TurnRunner); a saved chat is replayed into it (transcript.ts). AnswerView draws it.
 *
 * A model step can be streamed again from its start (the server retried): everything after the last step boundary
 * is taken back then (reset).
 */
export class AnswerState {
  private fullText = '';
  private textMark = 0;
  private workMark = 0;
  private reasoning: WorkItem | null = null;
  private frame = 0;
  private readonly steps = new Map<string, ToolStep>();

  readonly phase = signal<AnswerPhase>('running');
  /** A side question the running turn has not come to yet (it answers between its steps). */
  readonly waiting = signal(false);
  /** When it started (ms since 1970). */
  readonly startedAt: number;
  /** How long it took, once it ended (a saved chat knows it from its times). */
  readonly milliseconds = signal(0);
  readonly endedAt = signal<number | null>(null);
  /** The work list is shown. */
  readonly open = signal(true);
  readonly work = signal<WorkItem[]>([]);
  /** The answer text (markdown), shown at most once per frame while it streams. */
  readonly text = signal('');
  readonly approvals = signal<ApprovalRequest[]>([]);
  readonly trusts = signal<TrustRequest[]>([]);
  /** The options of the agent's question (ask_user), when the answer ended on one. */
  readonly question = signal<string[]>([]);
  readonly errors = signal<string[]>([]);
  readonly usage = signal<TokenUsage | null>(null);
  /** The number of the user's turn this answer belongs to (a fork starts from it), null for a side answer. */
  turn: number | null = null;

  /** The files the turn's edits changed (an edit that failed changed nothing). */
  readonly changedFiles = computed<ChangedFile[]>(() => {
    const byPath = new Map<string, ChangedFile>();
    for (const item of this.work()) {
      if (item.kind !== 'tool' || !item.step.edit || !item.step.done() || item.step.failed()) continue;
      const key = item.step.path.toLowerCase();
      const known = byPath.get(key) ?? { path: item.step.path, added: 0, removed: 0 };
      const changes = item.step.changes()!;
      byPath.set(key, { ...known, added: known.added + changes.added, removed: known.removed + changes.removed });
    }
    return [...byPath.values()];
  });

  constructor(
    /** A turn running now (false: drawn from a saved chat). */
    readonly live: boolean,
    startedAt?: number,
  ) {
    this.startedAt = startedAt ?? Date.now();
    this.open.set(live);
  }

  addReasoning(text: string): void {
    if (!text) return;
    if (!this.reasoning) {
      this.reasoning = { kind: 'reasoning', text: signal('') };
      this.work.update((items) => [...items, this.reasoning!]);
    }
    if (this.reasoning.kind === 'reasoning') this.reasoning.text.update((before) => before + text);
  }

  addText(text: string): void {
    if (!text) return;
    this.fullText += text;
    this.showText();
  }

  /** The text so far (not waiting for the next frame). */
  get textSoFar(): string {
    return this.fullText;
  }

  /** A model step ended here: a retry of the next one takes back only what comes after this point. */
  boundary(): void {
    this.reasoning = null;
    this.workMark = this.work().length;
    this.textMark = this.fullText.length;
  }

  /** The step is streamed again from its start: what it showed so far goes. */
  reset(): void {
    this.work.update((items) => items.slice(0, this.workMark));
    this.reasoning = null;
    this.fullText = this.fullText.slice(0, this.textMark);
    this.showText(true);
  }

  /** The step's text so far is replaced by its final text (a tool call written as text was shown live). */
  replaceStepText(text: string): void {
    this.fullText = this.fullText.slice(0, this.textMark) + text;
    this.showText();
  }

  /** The model called tools: text written before them was part of the work, not the answer - unless it asks the user
   * (ask_user ends the turn): then it is what the question is about, and stays. */
  addCalls(calls: ToolCall[]): void {
    const said = this.fullText.slice(this.textMark).trim();
    if (said && !calls.some((call) => call.name === 'ask_user')) {
      this.fullText = this.fullText.slice(0, this.textMark);
      this.showText(true);
      this.work.update((items) => [...items, { kind: 'reply', text: said }]);
    }
    this.reasoning = null;
    const startedAt = this.live ? Date.now() : null;
    const added = calls.map((call) => {
      const step = new ToolStep(call, startedAt);
      this.steps.set(call.id, step);
      return { kind: 'tool' as const, step };
    });
    this.work.update((items) => [...items, ...added]);
    this.boundary();
  }

  toolResult(id: string, content: string, milliseconds = 0): void {
    this.steps.get(id)?.finish(content, milliseconds);
  }

  step(id: string): ToolStep | undefined {
    return this.steps.get(id);
  }

  /** The helper (subagent, browser helper) still at work: the turn's "child" lines belong to it. */
  workingHelper(): ToolStep | null {
    const helpers = [...this.steps.values()].filter((step) => step.helperLog && !step.done());
    return helpers.at(-1) ?? null;
  }

  /** A "child" line of the turn: the helper's reasoning or what it did. */
  child(line: { think?: string; step?: number; text?: string }): void {
    const helper = this.workingHelper();
    if (!helper?.helperLog) return;
    if (line.think) {
      helper.helperLog.addThink(line.step ?? 0, line.think);
      return;
    }
    helper.childLine.set(String(line.text ?? ''));
    helper.helperLog.addAct(String(line.text ?? ''));
  }

  /** A note of the run (the reply hit the length limit and goes on ...). */
  addNotice(kind: string, text: string): void {
    this.work.update((items) => [...items, { kind: 'notice', textKey: kind ? 'notice_' + kind : null, text }]);
    this.boundary();
  }

  askApproval(request: Omit<ApprovalRequest, 'decision'>): void {
    this.approvals.update((all) => [...all, { ...request, decision: null }]);
  }

  approvalAnswered(id: string, decision: ApprovalRequest['decision']): void {
    this.approvals.update((all) => all.map((request) => (request.id === id ? { ...request, decision } : request)));
  }

  askTrust(request: TrustRequest): void {
    this.trusts.update((all) => [...all, request]);
  }

  /** The answer ended on the agent's question: its options become buttons (the list the text ends with goes). */
  ask(options: string[]): void {
    const chosen = options.map(String).filter(Boolean);
    if (!chosen.length) return;
    const list = chosen.map((option) => '- ' + option).join('\n');
    const text = this.fullText.trim();
    if (text.endsWith(list)) {
      this.fullText = text.slice(0, -list.length).trim();
      this.showText(true);
    }
    this.question.set(chosen);
  }

  addError(text: string): void {
    this.errors.update((all) => [...all, text]);
  }

  end(ending: Ending = {}): void {
    if (this.live && this.phase() === 'running') this.milliseconds.set(Date.now() - this.startedAt);
    this.phase.set(ending.stopped ? 'stopped' : 'done');
    this.endedAt.set(this.live ? Date.now() : null);
    for (const step of this.steps.values()) step.leaveUnfinished();
    if (ending.usage) this.usage.set(ending.usage);
    if (ending.foldWhenDone) this.open.set(false);
    this.showText(true);
  }

  /** A saved chat's answer: done already, its time from the chat's times. */
  endSaved(milliseconds: number, foldWhenDone: boolean): void {
    this.milliseconds.set(milliseconds);
    this.end({ foldWhenDone });
  }

  private showText(now = false): void {
    if (now || typeof requestAnimationFrame === 'undefined') {
      if (this.frame) cancelAnimationFrame(this.frame);
      this.frame = 0;
      this.text.set(this.fullText);
      return;
    }
    if (this.frame) return;
    this.frame = requestAnimationFrame(() => {
      this.frame = 0;
      this.text.set(this.fullText);
    });
  }
}
