import { ToolCall } from '../../answer/interfaces/tool-call';

/** One message of a chat as the server keeps it (GET /api/session, "items"). */
export interface SavedMessage {
  role: 'user' | 'assistant' | 'tool';
  /** user: what was sent; assistant: the step's text. */
  text?: string;
  reasoning?: string;
  calls?: ToolCall[];
  /** tool: which call it answers and its result. */
  id?: string;
  content?: string;
  /** A command done by maxedcode itself (/compact ...): not one of the chat's turns. */
  local?: boolean;
  /** How long the model took for this step. */
  ms?: number;
}
