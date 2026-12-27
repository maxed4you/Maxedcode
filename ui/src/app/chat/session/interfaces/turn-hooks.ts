import { ApprovalRequest } from '../../answer/interfaces/approval-request';
import { ChatSession } from '../chat-session';
import { QueuedMessage } from './queued-message';

/** What a running turn's lines ask of the window (Turns does it; tests record it). */
export interface TurnHooks {
  /** The server named the new chat (it has an id and a folder now). */
  named(session: ChatSession): void;
  /** A step waits for the user's yes or no. */
  approvalAsked(session: ChatSession, request: Omit<ApprovalRequest, 'decision'>): void;
  /** The answer to a side question (/btw) asked during the turn. */
  sideAnswered(session: ChatSession, id: string, question: string, answer: string, stopped: boolean): void;
  /** The turn ended before the model read these messages: they go into the next turn. */
  messagesLeft(session: ChatSession, messages: QueuedMessage[]): void;
}
