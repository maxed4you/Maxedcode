import { Service, inject } from '@angular/core';
import { AgentSettings } from '../../agent-settings/agent-settings';
import { Language } from '../../language/language';
import { Layout } from '../../layout/layout';
import { ServerApi } from '../../server/server-api';
import { copyText } from '../../shared/clipboard';
import { Toasts } from '../../shared/toast/toasts';
import { ChatSession } from '../session/chat-session';
import { LOCAL_COMMANDS } from '../session/constants/local-commands';
import { ChatSessions } from '../session/chat-sessions';
import { downloadChat } from '../session/download-chat';
import { ChatMode } from '../session/interfaces/chat-mode';
import { Seats } from '../session/seats';
import { Turns } from '../session/turns';
import { SideQuestions } from '../side-questions/side-questions';
import { CliCommands } from './cli-commands';
import { commandParts } from './command-parts';
import { CLI_SECTIONS } from './constants/cli-sections';
import { WINDOW_COMMANDS } from './constants/window-commands';

/** The mode each mode command picks (/act is the terminal's old name of Manual). */
const MODE_COMMANDS: Record<string, ChatMode> = { plan: 'plan', auto: 'auto', manual: 'manual', act: 'manual' };

/** Commands of the terminal that need nothing in the window (the input grows by itself, the window closes). */
const NOT_NEEDED = ['editor', 'quit'];

/**
 * What a "/" typed in the input does. Most commands are done right here (a mode, the effort, a side question, a
 * setting ...) and send nothing to the model; the ones that run a turn go to TurnCommands. A command the window
 * does not know goes to the model as a plain message.
 */
@Service()
export class Commands {
  private readonly turns = inject(Turns);
  private readonly chatSessions = inject(ChatSessions);
  private readonly seats = inject(Seats);
  private readonly sideQuestions = inject(SideQuestions);
  private readonly cliCommands = inject(CliCommands);
  private readonly agentSettings = inject(AgentSettings);
  private readonly layout = inject(Layout);
  private readonly server = inject(ServerApi);
  private readonly toasts = inject(Toasts);
  private readonly language = inject(Language);

  /** Does it here, when it is such a command: true = nothing more to send. */
  handle(session: ChatSession, text: string): boolean {
    const parts = commandParts(text);
    if (!parts) return false;
    const name = parts.name.toLowerCase();
    const args = parts.args;
    const mode = MODE_COMMANDS[name];
    if (mode) {
      this.seats.setMode(session, mode);
      if (args) this.send(session, args);
      return true;
    }
    switch (name) {
      case 'btw':
        if (args) this.sideQuestions.ask(session, args);
        else this.toasts.show(this.language.text('btwUsage'));
        return true;
      case 'export':
        downloadChat(session, this.language.text('you'));
        return true;
      case 'new':
        this.chatSessions.startNew();
        return true;
      case 'help':
        session.add({ kind: 'help' });
        return true;
    }
    return this.terminalCommand(session, name, args);
  }

  /** A command done here that carries no message for the agent ("/effort high" takes no attached files). */
  isCommandOnly(text: string): boolean {
    const parts = commandParts(text);
    if (!parts) return false;
    const name = parts.name.toLowerCase();
    if (['plan', 'auto', 'manual', 'act', 'run', 'btw', 'init', 'skill'].includes(name)) return !parts.args;
    if (['effort', 'memory', 'allow', 'deny', 'save', 'copy', 'search', 'history', 'sessions', 'resume', 'rewind', ...NOT_NEEDED].includes(name)) {
      return true;
    }
    if (LOCAL_COMMANDS.includes(name) || CLI_SECTIONS[name]) return true;
    return !this.cliCommands.has(parts.name) && WINDOW_COMMANDS.some((command) => command.name === name);
  }

  /** A message of a card's button or a mode command: into the running turn, or a turn of its own. */
  private send(session: ChatSession, text: string): void {
    if (session.running()) this.turns.deliver(session, { text });
    else this.turns.run(session, text);
  }

  /**
   * The terminal's commands that are a button or a setting here: done at once when they carry a value, else the
   * settings section that does the same opens.
   */
  private terminalCommand(session: ChatSession, name: string, args: string): boolean {
    const t = (key: string) => this.language.text(key);
    if (name === 'effort') {
      const levels = this.agentSettings.efforts();
      const level = args.toLowerCase();
      if (!levels.includes(level)) this.toasts.show('/effort ' + levels.join('|') + ' — ' + t('helpEffort'));
      else {
        this.seats.setEffort(session, level);
        this.toasts.show('effort: ' + level);
      }
      return true;
    }
    if (name === 'memory' && args) {
      this.cli(session, { do: 'note', text: args }, t('noteSaved'));
      return true;
    }
    if ((name === 'allow' || name === 'deny') && args) {
      this.cli(session, { do: 'rule-add', kind: name, rule: args }, t('rule_' + name) + ': ' + args);
      return true;
    }
    if ((name === 'model' || name === 'models') && args) {
      this.agentSettings
        .save({ model: args })
        .then((answer) => this.toasts.show(answer.error || t('secModels') + ': ' + args))
        .catch((error) => this.toasts.show(String(error.message ?? error)));
      return true;
    }
    if (name === 'save') {
      this.rename(session, args);
      return true;
    }
    if (name === 'copy') {
      this.copyChat(session, args === 'last');
      return true;
    }
    if (['search', 'history', 'sessions', 'resume'].includes(name)) {
      this.layout.searchChats(name === 'search' ? args : '');
      return true;
    }
    if (name === 'rewind') {
      this.toasts.show(t('helpRewind'));
      return true;
    }
    if (NOT_NEEDED.includes(name)) {
      this.toasts.show(t('cmdNotNeeded'));
      return true;
    }
    if (name === 'local') {
      this.layout.openSettings('launch');
      return true;
    }
    if (CLI_SECTIONS[name] && !(name === 'skill' && args)) {
      this.layout.openSettings(CLI_SECTIONS[name]);
      return true;
    }
    return false;
  }

  private cli(session: ChatSession, body: Record<string, unknown>, done: string): void {
    this.server
      .post<{ error?: string }>('/api/cli', { cwd: session.cwd(), ...body })
      .then((answer) => this.toasts.show(answer.error || done))
      .catch((error) => this.toasts.show(String(error.message ?? error)));
  }

  /** /save: a new name for the chat (asked for when none is given). */
  private rename(session: ChatSession, title: string): void {
    const chat = this.chatSessions.summaryOf(session);
    if (!chat) {
      this.toasts.show(this.language.text('btwNeedsChat'));
      return;
    }
    const name = title || prompt(this.language.text('rename'), session.title())?.trim();
    if (name) this.chatSessions.rename(chat, name).catch((error) => this.toasts.show(String(error.message ?? error)));
  }

  /** /copy: the whole chat (questions marked with ">"), /copy last: the last answer. */
  private async copyChat(session: ChatSession, lastOnly: boolean): Promise<void> {
    let messages = session.items.filter((m) => m.role === 'user' || (m.role === 'assistant' && m.text));
    if (lastOnly) messages = messages.filter((m) => m.role === 'assistant').slice(-1);
    const text = messages.map((m) => (!lastOnly && m.role === 'user' ? '> ' : '') + (m.text ?? '')).join('\n\n');
    if (await copyText(text)) this.toasts.show(this.language.text('copied'));
  }
}
