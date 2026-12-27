/** A chat as GET /api/sessions lists it. */
export interface ChatSummary {
  id: string;
  title: string;
  /** When it last changed, in seconds. */
  ts: number;
  /** The folder the chat works in. */
  cwd: string;
  project: string;
  running: boolean;
  archived?: boolean;
}
