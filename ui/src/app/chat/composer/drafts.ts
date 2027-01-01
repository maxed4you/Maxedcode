import { Service, WritableSignal, inject, signal } from '@angular/core';
import { WindowMemory } from '../../window-memory/window-memory';
import { AttachedFile } from '../message/interfaces/attached-file';
import { splitMessage } from '../message/message-format';
import { ChatSession } from '../session/chat-session';
import { QueuedMessage } from '../session/interfaces/queued-message';
import { Draft } from './interfaces/draft';

const NOTHING: Draft = { text: '', files: [], quotes: [] };

/**
 * What each chat's input holds and has not sent. The input shows the open chat's draft; switching chats or
 * reloading the window keeps it (memory "drafts" for the text, "draftFiles" for the files and quotes), under the
 * chat's id, or "new" for a chat the server has not named yet. A temporary chat's draft is only in its session.
 */
@Service()
export class Drafts {
  private readonly memory = inject(WindowMemory);
  private readonly shown = new WeakMap<ChatSession, WritableSignal<Draft>>();

  /** The chat's draft; read from the window's memory the first time. */
  of(session: ChatSession): WritableSignal<Draft> {
    let draft = this.shown.get(session);
    if (!draft) {
      draft = signal(this.saved(session));
      this.shown.set(session, draft);
    }
    return draft;
  }

  /** Changes a chat's draft and keeps it. */
  change(session: ChatSession, change: Partial<Draft>): void {
    const draft = this.of(session);
    draft.set({ ...draft(), ...change });
    this.keep(session, draft());
  }

  clear(session: ChatSession): void {
    this.change(session, NOTHING);
  }

  /** Attaches files (a file already attached is not added twice). */
  addFiles(session: ChatSession, files: AttachedFile[]): void {
    const now = this.of(session)().files;
    const fresh = files.filter((file, n) => !now.some((f) => f.path === file.path) && files.findIndex((f) => f.path === file.path) === n);
    if (fresh.length) this.change(session, { files: [...now, ...fresh] });
  }

  /** Messages back into a chat's input, before what is typed there; their quotes and files come back too. */
  putBack(session: ChatSession, messages: QueuedMessage[]): void {
    if (!messages.length) return;
    const parts = messages.map((message) => splitMessage(message.shown && !/📎\d/.test(message.shown) ? message.shown : message.text));
    const now = this.of(session)();
    this.change(session, {
      text: [...parts.map((part) => part.text), now.text.trim() ? now.text : ''].filter(Boolean).join('\n'),
      quotes: [...parts.flatMap((part) => part.quotes), ...now.quotes],
    });
    this.addFiles(session, parts.flatMap((part) => part.files));
  }

  private saved(session: ChatSession): Draft {
    if (session.ghost) return NOTHING;
    const key = keyOf(session);
    const extras = this.memory.get<Record<string, Omit<Draft, 'text'>>>('draftFiles', {})[key];
    return {
      text: this.memory.get<Record<string, string>>('drafts', {})[key] ?? '',
      files: (extras?.files ?? []).filter((file) => file?.path),
      quotes: extras?.quotes ?? [],
    };
  }

  private keep(session: ChatSession, draft: Draft): void {
    if (session.ghost) return;
    const key = keyOf(session);
    const texts = { ...this.memory.get<Record<string, string>>('drafts', {}) };
    if (draft.text) texts[key] = draft.text;
    else delete texts[key];
    this.memory.set('drafts', texts);
    const extras = { ...this.memory.get<Record<string, Omit<Draft, 'text'>>>('draftFiles', {}) };
    const files = draft.files.map(({ path, name, size, sha }) => ({ path, name, size, sha }));
    if (files.length || draft.quotes.length) extras[key] = { files, quotes: draft.quotes };
    else delete extras[key];
    this.memory.set('draftFiles', extras);
  }
}

function keyOf(session: ChatSession): string {
  return session.id() ?? 'new';
}
