/** A model the voice can use (a recognizer or a voice that speaks): its id, name, size, and whether it is here. */
export interface VoiceModel {
  id: string;
  name: string;
  mb: number;
  ready: boolean;
}
