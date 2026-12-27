import { Service, inject } from '@angular/core';
import { Chats } from '../../chats/chats';
import { Language } from '../../language/language';
import { ChatSummary } from '../../chats/interfaces/chat-summary';
import { sameFolder } from '../../projects/paths';
import { Projects } from '../../projects/projects';
import { ServerApi } from '../../server/server-api';
import { Toasts } from '../../shared/toast/toasts';
import { WindowMemory } from '../../window-memory/window-memory';
import { WindowSettings } from '../../window-settings/window-settings';
import { EDIT_TOOLS } from '../answer/constants/edit-tools';
import { Drafts } from '../composer/drafts';
import { ChatSession } from './chat-session';
import { ChatMode } from './interfaces/chat-mode';
import { MessageQueues } from './message-queues';
import { OpenChats } from './open-chats';
import { SavedChats } from './saved-chats';
import { Turns } from './turns';

/** Each chat's own mode and effort, as the window last had them (memory "seats"). */
type Seats = Record<string, { mode?: ChatMode; effort?: string }>;

const LAST_CHAT = 'mx.chat'; // the open chat, kept across a reload of the page (sessionStorage)

/** Opens chats: a new one, a saved one, the one open before the page was reloaded. */
@Service()
export class ChatSessions {
  private readonly openChats = inject(OpenChats);
  private readonly savedChats = inject(SavedChats);
  private readonly turns = inject(Turns);
  private readonly chats = inject(Chats);
  private readonly projects = inject(Projects);
  private readonly server = inject(ServerApi);
  private readonly settings = inject(WindowSettings);
  private readonly memory = inject(WindowMemory);
  private readonly queues = inject(MessageQueues);
  private readonly drafts = inject(Drafts);
  private readonly language = inject(Language);
  private readonly toasts = inject(Toasts);

  /** A new chat in the folder picked for new chats (an untouched new chat of that folder is kept). */
  startNew(): void {
    const shown = this.openChats.current();
    if (!shown.id() && !shown.running() && !shown.entries().length && sameFolder(shown.cwd(), this.projects.folder())) return;
    const session = new ChatSession(this.openChats.newKey(), null, this.projects.folder(), '');
    this.giveDefaults(session);
    this.show(session);
  }

  /** A new chat in another folder (it becomes the folder for new chats). */
  startIn(folder: string): void {
    this.projects.setFolder(folder);
    this.startNew();
  }

  /** Opens a chat of the list: its running turn is followed again, or its saved messages are drawn. */
  async open(summary: ChatSummary): Promise<void> {
    const running = this.openChats.runningChat(summary.id);
    if (running) {
      this.show(running);
      return;
    }
    const session = new ChatSession(summary.id, summary.id, summary.cwd, summary.title);
    this.giveDefaults(session);
    const seat = this.memory.get<Seats>('seats', {})[summary.id];
    if (seat?.mode) session.mode.set(seat.mode);
    session.effort.set(seat?.effort ?? '');
    this.show(session);
    const saved = await this.savedChats.load(session);
    // messages the model never got: a running turn still takes them; without one they go back into the input
    const waiting = this.queues.saved(summary.id);
    const unread = saved.steer ?? [];
    if (saved.running) {
      session.queue.set(waiting);
      session.steers.set(unread);
      this.turns.resume(session, saved.prompt ?? '', saved.started);
    } else if (waiting.length || unread.length) {
      this.drafts.putBack(session, [...unread, ...waiting]);
      this.queues.save(session);
      if (unread.length) this.server.post('/api/steer', { session: summary.id, clear: true }).catch(() => undefined);
    }
  }

  /**
   * A new chat from this one's start up to a turn (the terminal's /rewind). When a later turn edited files, the user
   * is asked whether they go back too.
   */
  async fork(turn: number): Promise<void> {
    const session = this.openChats.current();
    if (!session.id() || session.running()) return;
    let seen = 0;
    let laterEdits = false;
    for (const message of session.items) {
      if (message.role === 'user') {
        if (!message.local) seen++;
      } else if (seen > turn && (message.calls ?? []).some((call) => EDIT_TOOLS.has(call.name))) laterEdits = true;
    }
    const files = laterEdits && confirm(this.language.text('forkFiles'));
    const answer = await this.server.post<{ id?: string; error?: string; restored?: string[] }>('/api/fork', {
      session: session.id(),
      cwd: session.cwd(),
      turns: turn,
      files,
    });
    if (answer.error || !answer.id) {
      this.toasts.show(this.language.text('opFailed') + ': ' + (answer.error ?? '?'));
      return;
    }
    if (files) this.toasts.show(this.language.text('forkRestored') + ': ' + (answer.restored ?? []).length);
    await this.chats.load();
    const forked = this.chats.list().find((chat) => chat.id === answer.id);
    if (forked) await this.open(forked);
  }

  /** The chat as the list knows it (a chat named a moment ago may not be listed yet). */
  summaryOf(session: ChatSession): ChatSummary | null {
    const id = session.id();
    if (!id) return null;
    const listed = this.chats.list().find((chat) => chat.id === id);
    return listed ?? { id, cwd: session.cwd(), title: session.title(), ts: 0, project: '', running: session.running() };
  }

  /** A chat's new name: the open chat and a running one show it at once. */
  async rename(chat: ChatSummary, title: string): Promise<void> {
    await this.chats.rename(chat, title);
    for (const session of [this.openChats.current(), this.openChats.runningChat(chat.id)]) {
      if (session?.id() === chat.id) session.title.set(title);
    }
  }

  /** Moves a chat into the archive or back, and says so. */
  async archive(chat: ChatSummary, archived: boolean): Promise<void> {
    await this.chats.archive(chat, archived);
    this.toasts.show(this.language.text(archived ? 'archived' : 'unarchive'));
  }

  /** Deletes a chat after asking; a turn running in it is stopped and nothing more goes into it. */
  async remove(chat: ChatSummary): Promise<void> {
    const running = this.openChats.runningChat(chat.id);
    const isRunning = chat.running || !!running?.running();
    if (!confirm(this.language.text(isRunning ? 'deleteRunAsk' : 'deleteAsk'))) return;
    if (running) {
      running.stopping = true;
      running.deleted = true;
    }
    try {
      await this.chats.remove({ ...chat, running: isRunning });
    } catch (error) {
      if (running) running.deleted = false;
      throw error;
    }
    if (this.openChats.current().id() === chat.id) this.startNew();
  }

  /** After a reload: the chat that was open, if it is still in the list. */
  reopenLast(): void {
    const id = sessionStorage.getItem(LAST_CHAT);
    const summary = id ? this.chats.list().find((chat) => chat.id === id) : undefined;
    if (summary) this.open(summary);
    else this.startNew();
  }

  private show(session: ChatSession): void {
    this.openChats.current.set(session);
    this.chats.show(session.id());
    sessionStorage.setItem(LAST_CHAT, session.id() ?? '');
  }

  /** A new chat starts in the default mode, on the last effort level chosen anywhere (else the Settings one). */
  private giveDefaults(session: ChatSession): void {
    session.mode.set(this.settings.get<ChatMode>('mode', 'plan'));
    const last = this.memory.get('lastEffort', '');
    session.effort.set(/^[a-z0-9_-]{1,12}$/.test(last) ? last : this.settings.get('effort', ''));
  }
}
