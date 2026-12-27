/** The model server the agent uses, as GET /api/settings describes it. */
export interface ModelServer {
  online: boolean;
  /** Its models (the one in use first, when it says). */
  models: string[];
  /** The context window in tokens. */
  ctx: number;
  /** Which program it is: lmstudio, ollama, llamacpp, openai ... ('' when not known). */
  kind: string;
  has_key?: boolean;
}
