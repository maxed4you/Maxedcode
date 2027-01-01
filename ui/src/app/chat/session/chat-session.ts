import { computed, signal } from '@angular/core';
import { ChatEntry } from './interfaces/chat-entry';
import { ChatMode } from './interfaces/chat-mode';
import { ChatTimes } from './interfaces/chat-times';
import { QueuedMessage } from './interfaces/queued-message';
import { SavedMessage } from './interfaces/saved-message';
import { SteerMessage } from './interfaces/steer-message';
import { TurnStats } from './interfaces/turn-stats';

/**
 * One chat in the window: what its view shows, the messages as the server keeps them, its mode and effort, and
 * what waits to be sent. A running turn keeps streaming into its chat while another chat is open.
 */
export class ChatSession {
  /** Until the server names a new chat, it is known by this key ("new:3"). */
  readonly key: string;

  /** The chat's id on the server; null for a new chat that has had no turn yet. */
  readonly id = signal<string | null>(null);
  /** The folder the chat works in. */
  readonly cwd = signal('');
  readonly title = signal('');
  /** What the view shows, top to bottom. */
  readonly entries = signal<ChatEntry[]>([]);
  /** The messages as the server keeps them (the trace view, the export, the status line count them). */
  items: SavedMessage[] = [];
  times: ChatTimes | null = null;
  readonly mode = signal<ChatMode>('plan');
  /** The chat's own effort level; '' follows Settings. */
  readonly effort = signal('');

  /** A turn of this chat runs now. */
  readonly running = signal(false);
  /** The user stopped it; the turn ends soon. */
  stopping = false;
  /** Stop was pressed before the server named the chat: it is stopped once it is named. */
  stopWhenNamed = false;
  /** The chat was deleted while its turn ran: nothing more goes into it. */
  deleted = false;

  /** Messages for the turns after this one. */
  readonly queue = signal<QueuedMessage[]>([]);
  /** Messages sent into the running turn that the model has not read yet. */
  readonly steers = signal<SteerMessage[]>([]);
  /** Messages for the running turn that wait until the server has named the chat. */
  readonly early = signal<QueuedMessage[]>([]);
  /** Ids of sent messages the model has read already (an answer to the sending may come after the reading). */
  readonly seenSteers = new Set<string>();

  /** The status line's numbers for this chat. */
  readonly stats = signal<TurnStats | null>(null);
  /** The chat has nothing yet: the window shows its start screen. */
  readonly isEmpty = computed(() => !this.id() && !this.running() && !this.entries().length);

  /** A temporary chat (the ghost): its id from the start, before its first turn too; '' for every other chat. Nothing of it
   * goes into the window's memory (drafts, queue, mode), and the server keeps it only until it is closed. */
  readonly ghost: string;

  constructor(key: string, id: string | null, cwd: string, title: string, ghost = '') {
    this.key = key;
    this.ghost = ghost;
    this.id.set(id);
    this.cwd.set(cwd);
    this.title.set(title);
  }

  add(entry: ChatEntry): void {
    this.entries.update((all) => [...all, entry]);
  }

  /** How many turns and steps the saved messages hold (local commands are no turns). */
  countTurns(): TurnStats {
    let turns = 0;
    let steps = 0;
    for (const message of this.items) {
      if (message.role === 'user') {
        if (!message.local) turns++;
        steps = 0;
      } else if (message.role === 'assistant') steps++;
    }
    return { turns, steps };
  }
}
