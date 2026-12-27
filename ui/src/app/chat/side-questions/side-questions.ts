import { Service, inject, signal } from '@angular/core';
import { Language } from '../../language/language';
import { ServerApi } from '../../server/server-api';
import { AnswerState } from '../answer/answer-state';
import { ChatSession } from '../session/chat-session';
import { SidePopupState } from './interfaces/side-popup-state';

/** What POST /api/btw answers: the answer now, or (a turn runs) that the turn answers it between its steps. */
interface SideAnswer {
  text?: string;
  queued?: boolean;
  id?: string;
  error?: string;
}

/**
 * Side questions (/btw): asked with the chat's context, answered out of its history. The answer opens over the chat
 * like the terminal's /btw screen; closed before the answer came, the question goes on in the chat below, so the
 * answer is not lost. While a turn runs, the turn answers it between its steps (its "btw" line).
 */
@Service()
export class SideQuestions {
  private readonly server = inject(ServerApi);
  private readonly language = inject(Language);
  /** Questions a running turn will answer: id -> where the answer goes. */
  private readonly waiting = new Map<string, SidePopupState>();

  readonly popup = signal<SidePopupState | null>(null);

  async ask(session: ChatSession, question: string): Promise<void> {
    this.close();
    const shown: SidePopupState = { session, question, answer: new AnswerState(true), id: null };
    this.popup.set(shown);
    const reply = await this.server
      .post<SideAnswer>('/api/btw', { session: session.id(), cwd: session.cwd(), question, effort: session.effort() || null })
      .catch((error): SideAnswer => ({ error: String((error as Error).message ?? error) }));
    if (reply.queued && reply.id) {
      shown.id = reply.id;
      this.waiting.set(reply.id, shown);
      return;
    }
    if (reply.error) shown.answer.addError(reply.error === 'busy' ? this.language.text('busy') : reply.error);
    else shown.answer.addText(reply.text ?? '');
    shown.answer.end();
  }

  /** The running turn answered a side question between its steps. One asked elsewhere goes into the chat. */
  answered(session: ChatSession, id: string, question: string, text: string, stopped: boolean): void {
    const said = stopped ? this.language.text('stopped') : text;
    const waiting = this.waiting.get(id);
    this.waiting.delete(id);
    const answer = waiting?.answer ?? new AnswerState(true);
    answer.addText(said);
    answer.end();
    if (!waiting) session.add({ kind: 'side', question, answer });
  }

  close(): void {
    const shown = this.popup();
    if (!shown) return;
    this.popup.set(null);
    if (shown.id && this.waiting.get(shown.id) === shown) {
      shown.session.add({ kind: 'side', question: shown.question, answer: shown.answer });
    }
  }
}
