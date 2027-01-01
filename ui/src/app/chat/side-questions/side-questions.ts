import { Service, inject, signal } from '@angular/core';
import { Language } from '../../language/language';
import { ServerApi } from '../../server/server-api';
import { AnswerState } from '../answer/answer-state';
import { ChatSession } from '../session/chat-session';
import { TurnLine } from '../session/interfaces/turn-line';
import { SideQuestionState } from './interfaces/side-question-state';

/**
 * Side questions (/btw): asked with the chat's context, answered out of its history. Each has a card over the input
 * (SideDock): the chat stays in view, the input stays free. The answer is written there step by step (reasoning, then
 * text). While a turn runs, the turn answers between its steps, in its own lines; else the server answers at once.
 * A card closed before its answer is ready goes on in the chat, so the answer is not lost.
 */
@Service()
export class SideQuestions {
  private readonly server = inject(ServerApi);
  private readonly language = inject(Language);
  /** Questions without their whole answer yet, by id. */
  private readonly asked = new Map<string, SideQuestionState>();
  private count = 0;

  /** The cards of all chats, oldest first. */
  private readonly cards = signal<SideQuestionState[]>([]);

  /** The cards of a chat (opened again, a chat is another object with the same id). */
  of(session: ChatSession): SideQuestionState[] {
    return this.cards().filter((card) => card.session === session || (!!session.id() && card.session.id() === session.id()));
  }

  async ask(session: ChatSession, question: string): Promise<void> {
    this.of(session).forEach((card) => card.folded.set(true));
    const card = this.start(session, `btw-${Date.now()}-${++this.count}-${Math.random().toString(36).slice(2, 8)}`, question);
    card.answer.waiting.set(session.running());
    this.cards.update((all) => [...all, card]);
    const body = { session: session.id(), ghost: session.ghost || undefined, cwd: session.cwd(), question, effort: session.effort() || null, id: card.id, stream: true };
    try {
      await this.server.readLines('/api/btw', body, (line) => {
        if ((line as { queued?: boolean }).queued) card.queued = true;
        else this.line(session, line as TurnLine);
      });
      if (!card.queued) this.lost(card);
    } catch (error) {
      this.lost(card, String((error as Error).message ?? error));
    }
  }

  /** A line about a side question, from the running turn or from the question's own answer. One asked elsewhere (the
   * page was loaded again) goes into the chat. */
  line(session: ChatSession, line: TurnLine): void {
    const id = String(line['id'] ?? '');
    const card = this.asked.get(id) ?? (line.type === 'btw_delta' ? null : this.found(session, id, String(line['question'] ?? '')));
    if (!card) return;
    const answer = card.answer;
    answer.waiting.set(false);
    if (line.type === 'btw_delta') {
      if (line['reset']) answer.reset();
      answer.addReasoning(String(line['reasoning'] ?? ''));
      answer.addText(String(line['text'] ?? ''));
    } else if (line.type === 'btw') {
      this.asked.delete(id);
      const text = String(line['text'] ?? '');
      if (line['failed']) answer.addError(text);
      else if (!line['stopped']) answer.replaceStepText(text);
      answer.end({ stopped: !!line['stopped'] });
    }
  }

  /** The turn is over: a question it took and never answered (the connection was lost) waits no more. */
  turnOver(session: ChatSession): void {
    [...this.asked.values()].filter((card) => card.queued && card.session === session).forEach((card) => this.lost(card));
  }

  /** Esc: the newest card of the chat goes. -> false when there is none. */
  dismiss(session: ChatSession): boolean {
    const newest = this.of(session).at(-1);
    if (newest) this.close(session, newest);
    return !!newest;
  }

  close(session: ChatSession, card: SideQuestionState): void {
    if (card.answer.phase() === 'running') this.keep(session, card);
    else this.cards.update((all) => all.filter((other) => other !== card));
  }

  /** From the card into the chat, where it stays in view (still not in the chat's history). */
  keep(session: ChatSession, card: SideQuestionState): void {
    this.cards.update((all) => all.filter((other) => other !== card));
    session.add({ kind: 'side', question: card.question, answer: card.answer });
  }

  private start(session: ChatSession, id: string, question: string): SideQuestionState {
    const card: SideQuestionState = { id, session, question, answer: new AnswerState(true), folded: signal(false), queued: false };
    this.asked.set(id, card);
    return card;
  }

  private found(session: ChatSession, id: string, question: string): SideQuestionState {
    const card = this.start(session, id, question);
    card.queued = true;
    session.add({ kind: 'side', question, answer: card.answer });
    return card;
  }

  private lost(card: SideQuestionState, why = this.language.text('btwLost')): void {
    if (!this.asked.delete(card.id)) return; // answered
    card.answer.waiting.set(false);
    card.answer.addError(why);
    card.answer.end();
  }
}
