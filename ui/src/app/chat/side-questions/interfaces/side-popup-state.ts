import { AnswerState } from '../../answer/answer-state';
import { ChatSession } from '../../session/chat-session';

/** The side question shown over the chat: its chat, the question, its answer, and its id while a turn answers it. */
export interface SidePopupState {
  session: ChatSession;
  question: string;
  answer: AnswerState;
  /** Set when the running turn answers it between its steps (the server queued it). */
  id: string | null;
}
