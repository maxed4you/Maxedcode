import { Service, computed, inject, signal } from '@angular/core';
import { ServerApi } from '../server/server-api';
import { WindowMemory } from '../window-memory/window-memory';

/** A chat as GET /api/sessions lists it. */
export interface ChatSummary {
  id: string;
  title: string;
  /** When it last changed, in seconds. */
  ts: number;
  /** The folder the chat works in. */
  cwd: string;
  project: string;
  running: boolean;
  archived?: boolean;
}

/** One chat found by the text it holds (GET /api/search): its id and a piece of text with the words marked. */
export interface ChatHit {
  id: string;
  snippet: string;
}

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
  /** The id of the open chat; null for a new chat that has no turn yet. */
  readonly openId = signal<string | null>(null);
  /** Chats that finished while not open: id -> 1. */
  readonly unseen = signal<Record<string, number>>(this.memory.get('unseen', {}));
  /** The open chat as the list knows it. */
  readonly open = computed(() => this.list().find((chat) => chat.id === this.openId()) ?? null);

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
      this.memory.set('unseen', this.unseen());
    }
  }

  /** A turn ended in a chat that is not open: it gets the "finished" dot. */
  markUnseen(id: string): void {
    if (!id || id === this.openId()) return;
    this.unseen.update((all) => ({ ...all, [id]: 1 }));
    this.memory.set('unseen', this.unseen());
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
