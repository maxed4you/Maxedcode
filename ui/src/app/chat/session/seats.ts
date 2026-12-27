import { Service, inject } from '@angular/core';
import { ServerApi } from '../../server/server-api';
import { WindowMemory } from '../../window-memory/window-memory';
import { WindowSettings } from '../../window-settings/window-settings';
import { ChatSession } from './chat-session';
import { ChatMode } from './interfaces/chat-mode';
import { Seat } from './interfaces/seat';

/** An effort level the window may keep: a short lowercase word. */
const EFFORT_WORD = /^[a-z0-9_-]{1,12}$/;

/**
 * Each chat's mode (Manual, Accept edits, Auto, Plan) and effort level, remembered per chat (memory "seats").
 * The settings pick the defaults for new chats; the level chosen last in any chat is a new chat's level too.
 */
@Service()
export class Seats {
  private readonly memory = inject(WindowMemory);
  private readonly settings = inject(WindowSettings);
  private readonly server = inject(ServerApi);

  /** A new chat: the default mode, the last effort level chosen anywhere (else the Settings one). */
  giveDefaults(session: ChatSession): void {
    session.mode.set(this.settings.get<ChatMode>('mode', 'plan'));
    const last = this.memory.get('lastEffort', '');
    session.effort.set(EFFORT_WORD.test(last) ? last : this.settings.get('effort', ''));
  }

  /** A saved chat gets back the mode and effort it had. */
  restore(session: ChatSession): void {
    const seat = this.memory.get<Record<string, Seat>>('seats', {})[session.id() ?? ''];
    if (seat?.mode) session.mode.set(seat.mode);
    session.effort.set(seat?.effort ?? '');
  }

  /** A switch while a turn runs reaches the turn too, at its next step (as the terminal's Tab). */
  setMode(session: ChatSession, mode: ChatMode): void {
    session.mode.set(mode);
    this.remember(session);
    if (session.running() && session.id()) {
      this.server.post('/api/mode', { session: session.id(), mode }).catch(() => undefined);
    }
  }

  /** '' follows Settings. The level is remembered for new chats too. */
  setEffort(session: ChatSession, effort: string): void {
    session.effort.set(effort);
    this.remember(session);
    this.memory.set('lastEffort', effort);
  }

  private remember(session: ChatSession): void {
    const id = session.id();
    if (!id) return;
    const seats = { ...this.memory.get<Record<string, Seat>>('seats', {}) };
    seats[id] = { mode: session.mode(), effort: session.effort() };
    this.memory.set('seats', seats);
  }
}
