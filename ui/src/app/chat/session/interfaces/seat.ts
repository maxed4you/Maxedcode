import { ChatMode } from './chat-mode';

/** A chat's own mode and effort level, as the window last had them. */
export interface Seat {
  mode?: ChatMode;
  effort?: string;
}
