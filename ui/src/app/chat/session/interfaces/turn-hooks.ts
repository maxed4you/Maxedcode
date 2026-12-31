import { ApprovalRequest } from '../../answer/interfaces/approval-request';
import { ChatSession } from '../chat-session';
import { QueuedMessage } from './queued-message';
import { TurnLine } from './turn-line';

/** What a running turn's lines ask of the window (Turns does it; tests record it). */
export interface TurnHooks {
  /** The server named the new chat (it has an id and a folder now). */
  named(session: ChatSession): void;
  /** A step waits for the user's yes or no. */
  approvalAsked(session: ChatSession, request: Omit<ApprovalRequest, 'decision'>): void;
  /** A line about a side question (/btw) asked during the turn: btw_start, btw_delta or btw (its whole answer). */
  sideLine(session: ChatSession, line: TurnLine): void;
  /** The turn ended before the model read these messages: they go into the next turn. */
  messagesLeft(session: ChatSession, messages: QueuedMessage[]): void;
}
