/** GET /api/model-down: the agent's model server on this computer is off, and what can start it again. */
export interface ModelDown {
  down: boolean;
  /** The program that serves its address ("Basalt"), '' when none here is known. */
  label?: string;
  base: string;
  /** configs/connection.json and its folder. */
  settings?: string;
  configs?: string;
  /** Its program here, when one can start it. */
  program?: { kind: string; label: string } | null;
  /** Its last start (launch.json): the same way, model and context again. */
  again?: { kind: string; label: string; way: string; model: string; name: string; ctx: number; what: string } | null;
}
