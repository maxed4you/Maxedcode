import { ChatSession } from '../chat-session';
import { TurnLine } from './turn-line';

/**
 * Something that follows a chat's turns besides the chat itself (the voice reads the answer aloud). It gets every
 * line, and "_start" / "_end" around them; true = the line was its own, the chat does not show it.
 */
export type TurnListener = (session: ChatSession, line: TurnLine) => boolean | void;
