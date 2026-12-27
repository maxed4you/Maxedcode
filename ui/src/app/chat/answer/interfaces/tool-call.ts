/** A tool call of the model, as a turn's stream or a saved chat gives it. */
export interface ToolCall {
  id: string;
  name: string;
  /** Its arguments: JSON text (from the model) or already parsed. */
  args: unknown;
}
