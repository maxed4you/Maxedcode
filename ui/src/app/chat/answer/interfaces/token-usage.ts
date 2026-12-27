/** The tokens a model request used (OpenAI's usage, plus the cached part of the prompt when the server says). */
export interface TokenUsage {
  prompt_tokens: number;
  completion_tokens?: number;
  cached_tokens?: number;
}
