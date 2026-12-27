/** A note the user wrote on a changed line, sent to the agent with the others. */
export interface ReviewNote {
  path: string;
  line: string;
  text: string;
}
