/** GET /api/model-state: the agent's model server as the settings name it now, and whether it takes a connection. */
export interface ModelState {
  base: string;
  kind: string;
  /** On this computer: only such a server is asked every few seconds. */
  local: boolean;
  /** It takes a connection (null: not asked, it is elsewhere). */
  up: boolean | null;
}
