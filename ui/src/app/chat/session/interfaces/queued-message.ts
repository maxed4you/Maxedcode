/** A message waiting to go: `text` goes to the model, `shown` is what the chat shows (a command, its files). */
export interface QueuedMessage {
  text: string;
  shown?: string;
}
