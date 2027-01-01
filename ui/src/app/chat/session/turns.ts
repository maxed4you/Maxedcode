import { Service, inject } from '@angular/core';
import { Chats } from '../../chats/chats';
import { Language } from '../../language/language';
import { Notifier } from '../../notifications/notifier';
import { Projects } from '../../projects/projects';
import { ServerApi } from '../../server/server-api';
import { ServerError } from '../../server/server-error';
import { WindowSettings } from '../../window-settings/window-settings';
import { AnswerState } from '../answer/answer-state';
import { TurnCommands } from '../commands/turn-commands';
import { Drafts } from '../composer/drafts';
import { SideQuestions } from '../side-questions/side-questions';
import { splitMessage } from '../message/message-format';
import { ChatSession } from './chat-session';
import { QueuedMessage } from './interfaces/queued-message';
import { SteerMessage } from './interfaces/steer-message';
import { TurnHooks } from './interfaces/turn-hooks';
import { TurnLine } from './interfaces/turn-line';
import { isLocalCommand } from './local-command';
import { MessageQueues } from './message-queues';
import { OpenChats } from './open-chats';
import { SavedChats } from './saved-chats';
import { TurnListeners } from './turn-listeners';
import { TurnProgress } from './turn-progress';

const LONGEST_TITLE = 60;
const LONGEST_NOTICE = 140;

/** What the server answers to a message sent into a running turn (POST /api/steer). */
interface SteerAnswer {
  queued?: boolean;
  id?: string;
  idle?: boolean;
  taken?: boolean;
  error?: string;
}

/**
 * A chat's turns: a message is sent (POST /api/turn) and its answer is followed line by line as it comes; a turn the
 * server still runs is followed again from its first line (GET /api/watch). The server owns the turn: leaving the
 * chat or reloading the window does not stop it, only stop() does.
 *
 * While a turn runs, a new message goes, as Settings -> Chat says, into the running turn (the model reads it after
 * its current step), after it (the queue), or instead of it.
 */
@Service()
export class Turns {
  private readonly server = inject(ServerApi);
  private readonly openChats = inject(OpenChats);
  private readonly savedChats = inject(SavedChats);
  private readonly chats = inject(Chats);
  private readonly projects = inject(Projects);
  private readonly queues = inject(MessageQueues);
  private readonly drafts = inject(Drafts);
  private readonly settings = inject(WindowSettings);
  private readonly language = inject(Language);
  private readonly notifier = inject(Notifier);
  private readonly turnCommands = inject(TurnCommands);
  private readonly sideQuestions = inject(SideQuestions);
  private readonly listeners = inject(TurnListeners);

  /**
   * Sends a message as a new turn of the chat. `shown`: what the chat shows when it differs. A command that runs as
   * a turn (/compact, /init, a skill ...) is turned into its text first.
   */
  run(session: ChatSession, text: string, shown?: string): void {
    if (shown === undefined && this.turnCommands.startsTurn(text)) {
      void this.runCommand(session, text);
      return;
    }
    const body = {
      session: session.id(),
      ghost: session.ghost || undefined,
      cwd: session.cwd() || this.projects.folder(),
      prompt: text,
      mode: session.mode(),
      effort: session.effort() || null,
    };
    void this.follow(session, shown || text, text, null, (onLine) => this.server.readLines('/api/turn', body, onLine));
  }

  private async runCommand(session: ChatSession, text: string): Promise<void> {
    const turn = await this.turnCommands.toTurn(session, text);
    if (turn) this.run(session, turn.text, turn.shown);
  }

  /** Follows a turn the server still runs, from its first line (the chat as of its start is drawn already). */
  resume(session: ChatSession, prompt: string, startedSeconds: number | undefined): void {
    const path = '/api/watch?session=' + encodeURIComponent(session.id() ?? '') + '&from=0';
    void this.follow(session, prompt, prompt, startedSeconds ? startedSeconds * 1000 : null, (onLine) => this.server.readLines(path, null, onLine));
  }

  /** Ends the running turn on the server; queued messages stay and go next. */
  stop(session: ChatSession): void {
    if (!session.running()) return;
    session.stopping = true;
    if (session.id()) this.server.post('/api/stop', { session: session.id() }).catch(() => undefined);
    else session.stopWhenNamed = true;
  }

  /** A message while the turn runs: into it, after it or instead of it (Settings -> Chat, "busySend"). */
  deliver(session: ChatSession, message: QueuedMessage): void {
    const how = this.settings.get('busySend', 'steer');
    if (how === 'steer') {
      void this.steer(session, message);
      return;
    }
    if (how === 'interrupt') {
      session.queue.update((all) => [message, ...all]);
      this.stop(session);
    } else session.queue.update((all) => [...all, message]);
    this.queues.save(session);
  }

  /** Into the running turn: the model reads it after its current step; unread at the end, it comes back. */
  async steer(session: ChatSession, message: QueuedMessage): Promise<void> {
    if (!session.id()) {
      session.early.update((all) => [...all, message]); // the server has not named the chat yet
      return;
    }
    const waiting: SteerMessage = { id: null, text: message.text, shown: message.shown };
    session.steers.update((all) => [...all, waiting]);
    /** The waiting message replaced by another one (with its id), or taken out (null). */
    const replace = (next: SteerMessage | null) =>
      session.steers.update((all) => all.flatMap((other) => (other !== waiting ? [other] : next ? [next] : [])));
    try {
      const answer = await this.server.post<SteerAnswer>('/api/steer', { session: session.id(), text: message.text, shown: message.shown ?? null });
      if (answer.queued) {
        const id = answer.id ?? null;
        replace(id && session.seenSteers.has(id) ? null : { ...waiting, id }); // read already, before this answer came
      } else if (answer.idle) {
        replace(null); // the turn has just ended
        if (session.running()) this.queueAfter(session, message);
        else this.run(session, message.text, message.shown);
      } else throw new Error(answer.error || '?');
    } catch {
      replace(null);
      this.drafts.putBack(session, [message]);
    }
  }

  /** An unread message back out of the turn; `edit`: into the input. -> false when the model has read it already. */
  async takeBack(session: ChatSession, message: SteerMessage, edit: boolean): Promise<boolean> {
    if (!message.id) return false;
    const answer = await this.server.post<SteerAnswer>('/api/steer', { session: session.id(), take: message.id });
    if (!answer.taken) return false;
    session.steers.update((all) => all.filter((other) => other.id !== message.id));
    if (edit) this.drafts.putBack(session, [message]);
    return true;
  }

  /** A message for after the running turn. */
  queueAfter(session: ChatSession, message: QueuedMessage): void {
    session.queue.update((all) => [...all, message]);
    this.queues.save(session);
  }

  removeQueued(session: ChatSession, message: QueuedMessage, edit: boolean): void {
    session.queue.update((all) => all.filter((other) => other !== message));
    session.early.update((all) => all.filter((other) => other !== message));
    this.queues.save(session);
    if (edit) this.drafts.putBack(session, [message]);
  }

  private async follow(
    session: ChatSession,
    shown: string,
    prompt: string,
    startedAt: number | null,
    read: (onLine: (line: unknown) => void) => Promise<void>,
  ): Promise<void> {
    session.add({ kind: 'user', text: shown, time: startedAt ? null : Date.now() });
    const local = isLocalCommand(prompt);
    session.items.push({ role: 'user', text: prompt, local });
    const answer = new AnswerState(true, startedAt ?? undefined);
    session.add({ kind: 'answer', answer });
    if (!session.title()) session.title.set(titleOf(shown));
    session.running.set(true);
    this.openChats.startedRunning(session);
    const progress = new TurnProgress(session, answer, this.hooks(), (key) => this.language.text(key), this.foldWhenDone());
    let lost = false;
    let gone = false;
    this.listeners.tell(session, { type: '_start', text: shown });
    try {
      await read((line) => {
        if (!this.listeners.tell(session, line as TurnLine)) progress.apply(line as TurnLine);
      });
    } catch (error) {
      if (error instanceof ServerError && error.status === 404) gone = true; // ended meanwhile: the saved chat has it all
      else {
        lost = true;
        progress.answer.addError(this.language.text('failed') + ': ' + (error as Error).message);
      }
    }
    const stopped = session.stopping;
    this.turnEnded(session, progress, { lost, gone, local });
    this.listeners.tell(session, { type: '_end', error: lost, stopped });
  }

  private turnEnded(session: ChatSession, progress: TurnProgress, how: { lost: boolean; gone: boolean; local: boolean }): void {
    const stopped = session.stopping;
    session.running.set(false);
    session.stopping = false;
    session.stopWhenNamed = false;
    this.sideQuestions.turnOver(session);
    if (session.deleted) {
      session.early.set([]);
      session.steers.set([]);
      session.queue.set([]);
    }
    if (session.early().length) {
      session.queue.update((all) => [...session.early(), ...all]);
      session.early.set([]);
    }
    if (how.lost && session.queue().length) {
      // the server did not take the turn: nor would it take these
      this.drafts.putBack(session, session.queue());
      session.queue.set([]);
    }
    this.queues.save(session);
    this.openChats.stoppedRunning(session);
    const answer = progress.answer;
    if (how.gone) {
      answer.end();
      if (this.openChats.isShown(session)) this.savedChats.load(session).catch(() => undefined);
      return;
    }
    answer.turn = progress.turn;
    answer.end({ usage: progress.usage, stopped, foldWhenDone: this.foldWhenDone() });
    if (!how.local) {
      session.times = session.times ?? {};
      session.times.turns = { ...session.times.turns, [progress.turn]: { ms: answer.milliseconds() } };
    }
    if (progress.gotResult && !stopped) {
      const said = answer.textSoFar.replace(/[#*`>|_[\]]/g, '').trim().slice(0, LONGEST_NOTICE);
      this.notify(session, said || this.language.text('notifyDone'), this.language.text('notifyDone'));
      if (!session.queue().length && progress.question.length) answer.ask(progress.question);
    }
    session.stats.set({ turns: progress.turn, steps: progress.steps, usage: progress.usage, timing: progress.timing });
    if (!this.openChats.isShown(session) && session.id()) this.chats.markUnseen(session.id()!);
    this.chats.load().catch(() => undefined);
    const next = session.queue()[0];
    if (next) {
      session.queue.update((all) => all.slice(1));
      this.queues.save(session);
      this.run(session, next.text, next.shown);
    }
  }

  private hooks(): TurnHooks {
    return {
      named: (session) => {
        this.openChats.named(session);
        this.chats.load().catch(() => undefined);
        const early = session.early();
        session.early.set([]);
        early.forEach((message) => this.steer(session, message));
        if (session.stopWhenNamed) this.server.post('/api/stop', { session: session.id() }).catch(() => undefined);
      },
      approvalAsked: (session, request) => {
        const target = String(request.input['command'] ?? request.input['path'] ?? request.tool);
        this.notify(session, this.language.text('apHead') + ' ' + target, this.language.text('ghostAsks'));
      },
      sideLine: (session, line) => this.sideQuestions.line(session, line),
      messagesLeft: (session, messages) => {
        session.queue.update((all) => [...messages, ...all]);
        this.queues.save(session);
      },
    };
  }

  /** The system keeps its notifications: a temporary chat's says nothing about the chat (`plain`). */
  private notify(session: ChatSession, text: string, plain: string): void {
    const shown = this.openChats.isShown(session);
    if (session.ghost) this.notifier.notify(this.language.text('ghostTitle'), plain, shown);
    else this.notifier.notify(session.title(), text, shown);
  }

  private foldWhenDone(): boolean {
    return this.settings.get('fold', 'done') === 'done';
  }
}

/** A new chat's title: its first message's text (or its files' names). */
function titleOf(message: string): string {
  const parts = splitMessage(message);
  return (parts.text || parts.files.map((file) => file.name).join(', ') || message).slice(0, LONGEST_TITLE);
}
