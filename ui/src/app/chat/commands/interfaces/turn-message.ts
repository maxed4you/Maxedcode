/** What a command sends as a turn: the text for the model, and what the chat shows for it (the command typed). */
export interface TurnMessage {
  text: string;
  shown: string;
}
