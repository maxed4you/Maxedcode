import { SavedMessage } from '../../../session/interfaces/saved-message';

/** One turn in the trace view: its number and its messages (those that match the search, when searching). */
export interface TraceTurn {
  number: number;
  messages: SavedMessage[];
}
