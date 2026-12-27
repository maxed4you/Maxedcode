import { Service } from '@angular/core';
import { ChatSession } from './chat-session';
import { TurnLine } from './interfaces/turn-line';
import { TurnListener } from './interfaces/turn-listener';

/** The listeners of the chats' turns (Turns tells them every line). */
@Service()
export class TurnListeners {
  private readonly listeners: TurnListener[] = [];

  add(listener: TurnListener): void {
    this.listeners.push(listener);
  }

  /** -> true when a listener took the line as its own. */
  tell(session: ChatSession, line: TurnLine): boolean {
    let taken = false;
    for (const listener of this.listeners) if (listener(session, line)) taken = true;
    return taken;
  }
}
