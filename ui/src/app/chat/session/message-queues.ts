import { Service, inject } from '@angular/core';
import { WindowMemory } from '../../window-memory/window-memory';
import { ChatSession } from './chat-session';
import { QueuedMessage } from './interfaces/queued-message';

/** The messages that wait for a chat's next turn outlive a reload of the window (memory "queues"). */
@Service()
export class MessageQueues {
  private readonly memory = inject(WindowMemory);

  /** What waited for this chat when the window was last open. */
  saved(id: string): QueuedMessage[] {
    return (this.memory.get<Record<string, QueuedMessage[]>>('queues', {})[id] ?? []).filter((message) => message?.text);
  }

  /** Keeps the chat's queue (a chat the server has not named yet has nothing to keep it under). */
  save(session: ChatSession): void {
    const id = session.id();
    if (!id || session.ghost) return;
    const all = { ...this.memory.get<Record<string, QueuedMessage[]>>('queues', {}) };
    if (session.queue().length) all[id] = session.queue();
    else delete all[id];
    this.memory.set('queues', all);
  }
}
