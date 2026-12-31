/** Another coding agent open on this computer, as GET /api/peers lists it. */
export interface OpenAgent {
  ref: string;
  /** Claude Code, Codex ... */
  program: string;
  name: string;
  cwd: string;
  state: 'free' | 'busy' | 'asks';
  /** Its window takes no messages from outside. */
  closed: boolean;
}
