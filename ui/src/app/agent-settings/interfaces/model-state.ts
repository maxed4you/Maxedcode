/** GET /api/model-state: the agent's model server as the settings name it now, and whether it takes a connection. */
export interface ModelState {
  base: string;
  kind: string;
  /** On this computer: only such a server is asked every few seconds. */
  local: boolean;
  /** It takes a connection (null: not asked, it is elsewhere). */
  up: boolean | null;
  /** The context window it told, 0 until then: it is off, or its model still loads. */
  ctx?: number;
  /** The model it told, '' until then: a server that loads may name it after the context. */
  model?: string;
}
