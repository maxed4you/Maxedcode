/** A message sent into the running turn: the model reads it after its current step. `id` once the server has it. */
export interface SteerMessage {
  id: string | null;
  text: string;
  shown?: string;
}
