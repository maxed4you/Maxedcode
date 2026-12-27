/** One JSON line of a running turn (maxedcode's stream-json, plus the server's own "session" and "exit"). */
export interface TurnLine {
  type: string;
  [field: string]: unknown;
}
