import { ToolArgs } from './tool-args';

/** Manual / Accept edits: a step waits for the user's answer (the turn's "approval" line). */
export interface ApprovalRequest {
  id: string;
  tool: string;
  input: ToolArgs;
  /** null while it waits; then what the user answered. */
  decision: 'allow' | 'always' | 'deny' | null;
}
