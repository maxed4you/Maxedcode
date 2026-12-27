/** How fast the model was in a turn (the "result" line's timing). */
export interface TurnTiming {
  gen_tokens?: number;
  gen_ms?: number;
  read_tokens?: number;
  read_ms?: number;
  model_ms?: number;
}
