/** One event of the voice process (GET /api/voice-events): what it heard, its state, a question for the turn. */
export interface VoiceEvent {
  type: 'command' | 'stop' | 'question' | 'side' | 'approve' | 'dictation' | 'hearing' | 'state' | 'attached' | 'error' | 'quit';
  /** command: the message for the chat, and the words said. */
  message?: string;
  text?: string;
  question?: string;
  answer?: string;
  passed?: boolean;
  id?: string;
  ok?: boolean;
  state?: string;
  name?: string;
  /** hearing: the words are of a dictation (they go into the input), not of a talk. */
  dictation?: boolean;
}
