/** A start asked for: which program, which way, and for its own start the model, the context and the settings. */
export interface StartRequest {
  kind: string;
  /** The program's name, and what it would start (a model, or an own way). */
  label: string;
  name: string;
  way: string;
  model?: string | null;
  ctx?: number | null;
  opts?: Record<string, string> | null;
}
