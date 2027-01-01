import { Service, computed, inject, signal } from '@angular/core';
import { ServerApi } from '../server/server-api';
import { WindowMemory } from '../window-memory/window-memory';
import { ChatHit } from './interfaces/chat-hit';
import { ChatSummary } from './interfaces/chat-summary';

/** How a temporary chat's id begins (webapp/ghosts.py). */
const GHOST_ID = 'ghost-';

/**
 * The window's chats: the list the server keeps (~/.maxedcode/sessions), which one is open, and which ones
 * finished a turn while another chat was open (a dot in the list until it is opened).
 */
@Service()
export class Chats {
  private readonly server = inject(ServerApi);
  private readonly memory = inject(WindowMemory);

  /** Every chat of the window, newest first. */
  readonly list = signal<ChatSummary[]>([]);
  /** The chats the server keeps on the disk, and the temporary ones it does not. */
  readonly saved = computed(() => this.list().filter((chat) => !chat.ghost));
  readonly ghosts = computed(() => this.list().filter((chat) => chat.ghost));
  /** The id of the open chat; null for a new chat that has no turn yet. */
  readonly openId = signal<string | null>(null);
  /** Chats that finished while not open: id -> 1. */
  readonly unseen = signal<Record<string, number>>(this.memory.get('unseen', {}));

  async load(): Promise<void> {
    const list = await this.server.get<ChatSummary[]>('/api/sessions');
    this.list.set(Array.isArray(list) ? list : []);
  }

  /** Opens a chat: it is no longer unseen. */
  show(id: string | null): void {
    this.openId.set(id);
    if (id && this.unseen()[id]) {
      this.unseen.update((all) => {
        const rest = { ...all };
        delete rest[id];
        return rest;
      });
      this.keepUnseen();
    }
  }

  /** A turn ended in a chat that is not open: it gets the "finished" dot. */
  markUnseen(id: string): void {
    if (!id || id === this.openId()) return;
    this.unseen.update((all) => ({ ...all, [id]: 1 }));
    this.keepUnseen();
  }

  /** In the window's memory, without the temporary chats. */
  private keepUnseen(): void {
    this.memory.set('unseen', Object.fromEntries(Object.entries(this.unseen()).filter(([id]) => !id.startsWith(GHOST_ID))));
  }

  /** A chat's new name; while its turn runs the server keeps it and writes it when the turn ends. */
  async rename(chat: ChatSummary, title: string): Promise<void> {
    await this.server.post('/api/rename', { session: chat.id, cwd: chat.cwd, title });
    await this.load();
  }

  async archive(chat: ChatSummary, archived: boolean): Promise<void> {
    await this.server.post('/api/archive', { session: chat.id, on: archived });
    await this.load();
  }

  /** Deletes a chat; a running turn in it is stopped first. */
  async remove(chat: ChatSummary): Promise<void> {
    await this.server.post('/api/delete', { session: chat.id, cwd: chat.cwd, stop: chat.running });
    if (this.openId() === chat.id) this.openId.set(null);
    await this.load();
  }

  /** Chats whose text holds the words (the CLI's search index). */
  async search(words: string): Promise<ChatHit[]> {
    const hits = await this.server.get<ChatHit[]>('/api/search?q=' + encodeURIComponent(words));
    return Array.isArray(hits) ? hits : [];
  }
}
