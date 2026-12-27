import { AnswerState } from '../../answer/answer-state';

/** One thing in a chat's view, top to bottom. */
export type ChatEntry =
  /** The user's message (time: ms since 1970, when it was sent in this window). */
  | { kind: 'user'; text: string; time: number | null }
  | { kind: 'answer'; answer: AnswerState }
  /** A side question (/btw, or said to the voice while a turn ran) and its answer, out of the chat's history. */
  | { kind: 'side'; question: string; answer: AnswerState; labelKey?: string }
  /** /help: the commands the window understands. */
  | { kind: 'help' };
