import { ChatTimes } from './chat-times';
import { SavedMessage } from './saved-message';
import { SteerMessage } from './steer-message';

/** What GET /api/session answers: a saved chat, or one whose turn still runs. */
export interface SavedChat {
  id: string;
  cwd: string;
  items: SavedMessage[];
  times?: ChatTimes | null;
  /** The chat's last mode, when its messages say. */
  mode?: string | null;
  /** A turn runs now: what it was asked and when it started (seconds), to follow it again. */
  running?: boolean;
  prompt?: string;
  started?: number;
  /** Messages sent into a turn that the model never read. */
  steer?: SteerMessage[];
}
