import { Service, inject, signal } from '@angular/core';
import { WindowMemory } from '../../window-memory/window-memory';
import { splitMessage } from '../message/message-format';
import { ChatSession } from '../session/chat-session';
import { QueuedMessage } from '../session/interfaces/queued-message';
import { Draft } from './interfaces/draft';

const NOTHING: Draft = { text: '', files: [], quotes: [] };

/**
 * What each chat's input holds and has not sent: switching chats or reloading the window keeps it (memory "drafts"
 * for the text, "draftFiles" for the files and quotes), under the chat's id, or "new" for a chat not named yet.
 */
@Service()
export class Drafts {
  private readonly memory = inject(WindowMemory);

  /** Changes when a draft was changed from outside the input (messages put back): the input reads it again. */
  readonly changedOutside = signal(0);

  get(session: ChatSession): Draft {
    const key = keyOf(session);
    const extras = this.memory.get<Record<string, Omit<Draft, 'text'>>>('draftFiles', {})[key];
    return {
      text: this.memory.get<Record<string, string>>('drafts', {})[key] ?? '',
      files: (extras?.files ?? []).filter((file) => file?.path),
      quotes: extras?.quotes ?? [],
    };
  }

  set(session: ChatSession, draft: Draft): void {
    const key = keyOf(session);
    const texts = { ...this.memory.get<Record<string, string>>('drafts', {}) };
    if (draft.text) texts[key] = draft.text;
    else delete texts[key];
    this.memory.set('drafts', texts);
    const extras = { ...this.memory.get<Record<string, Omit<Draft, 'text'>>>('draftFiles', {}) };
    const files = draft.files.filter((file) => file.path).map(({ path, name, size, sha }) => ({ path, name, size, sha }));
    if (files.length || draft.quotes.length) extras[key] = { files, quotes: draft.quotes };
    else delete extras[key];
    this.memory.set('draftFiles', extras);
  }

  clear(session: ChatSession): void {
    this.set(session, NOTHING);
  }

  /** Messages back into a chat's input, before what is typed there; their quotes and files come back too. */
  putBack(session: ChatSession, messages: QueuedMessage[]): void {
    if (!messages.length) return;
    const parts = messages.map((message) => splitMessage(message.shown && !/📎\d/.test(message.shown) ? message.shown : message.text));
    const now = this.get(session);
    const files = [...parts.flatMap((part) => part.files), ...now.files];
    this.set(session, {
      text: [...parts.map((part) => part.text), now.text.trim() ? now.text : ''].filter(Boolean).join('\n'),
      files: files.filter((file, n) => files.findIndex((other) => other.path === file.path) === n),
      quotes: [...parts.flatMap((part) => part.quotes), ...now.quotes],
    });
    this.changedOutside.update((n) => n + 1);
  }
}

function keyOf(session: ChatSession): string {
  return session.id() ?? 'new';
}
