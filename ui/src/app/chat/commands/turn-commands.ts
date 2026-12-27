import { Service, inject } from '@angular/core';
import { ServerApi } from '../../server/server-api';
import { Toasts } from '../../shared/toast/toasts';
import { ChatSession } from '../session/chat-session';
import { LOCAL_COMMANDS } from '../session/constants/local-commands';
import { Seats } from '../session/seats';
import { CliCommands } from './cli-commands';
import { commandParts } from './command-parts';
import { INIT_PROMPT, RUN_PROMPT } from './constants/command-prompts';
import { TurnMessage } from './interfaces/turn-message';

/**
 * Commands that run as a turn of their own: the terminal's local ones (/compact ...), /run, /init, a skill or a
 * custom command of the folder. While a turn runs they wait in the queue, then become their text for the model.
 */
@Service()
export class TurnCommands {
  private readonly server = inject(ServerApi);
  private readonly cliCommands = inject(CliCommands);
  private readonly seats = inject(Seats);
  private readonly toasts = inject(Toasts);

  startsTurn(text: string): boolean {
    const parts = commandParts(text);
    if (!parts) return false;
    const name = parts.name.toLowerCase();
    return (
      LOCAL_COMMANDS.includes(name) ||
      name === 'run' ||
      name === 'init' ||
      (name === 'skill' && !!parts.args) ||
      this.cliCommands.has(parts.name)
    );
  }

  /** The turn a command runs; null when there is none (a skill the server could not expand: said in a toast). */
  async toTurn(session: ChatSession, text: string): Promise<TurnMessage | null> {
    const parts = commandParts(text);
    if (!parts) return null;
    const name = parts.name.toLowerCase();
    // the terminal's local commands: done by maxedcode for this chat, nothing goes to the model
    if (LOCAL_COMMANDS.includes(name)) return { text: '/' + name + (parts.args ? ' ' + parts.args : ''), shown: text };
    if (name === 'run') {
      if (session.mode() === 'plan') this.seats.setMode(session, 'manual'); // leave Plan and do what was planned
      return { text: parts.args || RUN_PROMPT, shown: text };
    }
    if (name === 'init') return { text: INIT_PROMPT, shown: text };
    const skill = name === 'skill' ? parts.args.split(/\s+/)[0] : parts.name;
    const args = name === 'skill' ? parts.args.slice(skill.length).trim() : parts.args;
    const answer = await this.server
      .post<{ text?: string; error?: string }>('/api/expand', { cwd: session.cwd(), name: skill, args })
      .catch((error) => ({ text: undefined, error: String((error as Error).message ?? error) }));
    if (answer.error || !answer.text) {
      this.toasts.show(answer.error || '?');
      return null;
    }
    return { text: answer.text, shown: text };
  }
}
