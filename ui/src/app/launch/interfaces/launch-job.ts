/** A start or stop that runs now or ended a moment ago (GET /api/launch?job=1). */
export interface LaunchJob {
  do: 'start' | 'stop';
  kind: string;
  model?: string;
  /** Its lines: what the program says now first. */
  lines: string[];
  /** How far a model load is, when the program says (0-100). */
  pct?: number | null;
  secs: number;
  /** Seconds since it ended. */
  age?: number;
  /** null while it runs. */
  result: { ok: boolean; model?: string; ctx?: number; base?: string; saved?: boolean; error?: string; text?: string } | null;
  error?: string;
}
