import { WritableSignal } from '@angular/core';
import { AnswerState } from '../../answer/answer-state';
import { ChatSession } from '../../session/chat-session';

/** A side question on its way: its chat, the question, its answer. */
export interface SideQuestionState {
  /** Its name on the server ("btw-..."): the lines about it carry it. */
  id: string;
  session: ChatSession;
  question: string;
  answer: AnswerState;
  /** Its card over the input shows only the head. */
  folded: WritableSignal<boolean>;
  /** The running turn has it: the answer comes in the turn's lines. */
  queued: boolean;
}
