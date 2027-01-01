import { Service, signal } from '@angular/core';
import { ChatSession } from './chat-session';

/**
 * The chat shown now, and the chats whose turn runs (a running chat keeps its session object, so opening it again
 * shows the same live answer). A chat is known by its key until the server names it, then by its id.
 */
@Service()
export class OpenChats {
  private readonly running = new Map<string, ChatSession>();
  /** Temporary chats that have begun: only these objects know their draft, mode and queue. */
  private readonly ghosts = new Map<string, ChatSession>();
  private newChats = 0;

  /** The chat the window shows. */
  readonly current = signal<ChatSession>(new ChatSession('new:0', null, '', ''));

  /** A key for a new chat. */
  newKey(): string {
    return 'new:' + ++this.newChats;
  }

  isShown(session: ChatSession): boolean {
    return this.current() === session;
  }

  /** The running chat with this id, if any. */
  runningChat(id: string): ChatSession | undefined {
    return this.running.get(id);
  }

  /** The chat as it was left, if the window still has it: its turn runs, or it is a temporary one. */
  kept(id: string): ChatSession | undefined {
    return this.running.get(id) ?? this.ghosts.get(id);
  }

  keepGhost(session: ChatSession): void {
    if (session.ghost) this.ghosts.set(session.ghost, session);
  }

  forgetGhost(id: string): void {
    this.ghosts.delete(id);
  }

  startedRunning(session: ChatSession): void {
    this.keepGhost(session);
    this.running.set(session.id() ?? session.key, session);
  }

  /** The server named a new chat: from now on it is known by its id. */
  named(session: ChatSession): void {
    this.running.delete(session.key);
    if (session.id()) this.running.set(session.id()!, session);
  }

  stoppedRunning(session: ChatSession): void {
    this.running.delete(session.id() ?? session.key);
    this.running.delete(session.key);
  }
}
