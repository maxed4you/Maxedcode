import { SavedMessage } from '../../session/interfaces/saved-message';
import { TraceTurn } from './interfaces/trace-turn';

/** All the text of a message the trace search looks in. */
function searchableText(message: SavedMessage): string {
  const calls = (message.calls ?? []).map((call) => call.name + ' ' + JSON.stringify(call.args ?? ''));
  return [message.text, message.reasoning, message.content, ...calls].filter(Boolean).join('\n').toLowerCase();
}

/**
 * A chat's messages cut into turns (a user message starts one). With a search, only the messages that contain it
 * stay, and turns left with none are dropped.
 */
export function traceTurns(items: SavedMessage[], search: string): TraceTurn[] {
  const needle = search.trim().toLowerCase();
  const turns: TraceTurn[] = [];
  for (const message of items) {
    if (message.role === 'user' || !turns.length) turns.push({ number: turns.length + 1, messages: [] });
    if (!needle || searchableText(message).includes(needle)) turns[turns.length - 1].messages.push(message);
  }
  return needle ? turns.filter((turn) => turn.messages.length) : turns;
}
