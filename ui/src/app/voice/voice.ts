import { Service, computed, effect, inject, signal } from '@angular/core';
import { ChatSession } from '../chat/session/chat-session';
import { Drafts } from '../chat/composer/drafts';
import { AnswerState } from '../chat/answer/answer-state';
import { TurnLine } from '../chat/session/interfaces/turn-line';
import { OpenChats } from '../chat/session/open-chats';
import { TurnListeners } from '../chat/session/turn-listeners';
import { Turns } from '../chat/session/turns';
import { Language } from '../language/language';
import { Layout } from '../layout/layout';
import { ServerApi } from '../server/server-api';
import { Toasts } from '../shared/toast/toasts';
import { WindowSettings } from '../window-settings/window-settings';
import { VoiceEvent } from './interfaces/voice-event';
import { VoiceInfo } from './interfaces/voice-info';
import { joinWords } from './join-words';

const TEXT_EVERY = 120; // ms: streamed text goes to the voice in pieces
const THINK_EVERY = 2500; // ms: the reasoning goes to the second voice this often at most
const EVENTS_WAIT = 20; // s: one long wait for the voice's events

/**
 * The voice (agent/maxedcode/voice): a process of its own that owns the microphone and the speakers. The wave
 * button connects the open chat to it: what is said goes into the chat, the answers are read aloud as they are
 * written. The microphone button dictates into the input (during a talk it mutes the microphone).
 */
@Service()
export class Voice {
  private readonly server = inject(ServerApi);
  private readonly openChats = inject(OpenChats);
  private readonly turns = inject(Turns);
  private readonly drafts = inject(Drafts);
  private readonly layout = inject(Layout);
  private readonly settings = inject(WindowSettings);
  private readonly language = inject(Language);
  private readonly toasts = inject(Toasts);

  readonly info = signal<VoiceInfo | null>(null);
  /** What the voice does now: listen, speak, think, dictate, off (the microphone is muted) ... */
  readonly state = signal('');
  /** The open chat is connected to the voice (a talk). */
  readonly attached = signal(false);
  readonly dictating = signal(false);
  /** The words of the phrase being said in a talk, so far (empty when none): shown over the input. */
  readonly hearing = signal('');
  /** The input as it was before the phrase being dictated: its words so far follow it. */
  private dictatedBefore: string | null = null;
  /** The voice loads (~4 s): a click meanwhile takes it back. */
  readonly starting = signal(false);

  /** The voice is on (Settings -> Voice): its buttons show by the input. Not set: on when its models are there. */
  readonly enabled = computed(() => this.settings.get<boolean>('voice', this.info()?.ready ?? false));
  /** Its packages and models download now; how far, 0 to 100. */
  readonly installing = computed(() => !!this.info()?.job?.busy);
  readonly installed = computed(() => Math.round((this.info()?.job?.part ?? 0) * 100));

  private eventsFrom = -1;
  private following = false;
  /** The chat whose turn is read aloud now. */
  private turnChat: ChatSession | null = null;
  private text = '';
  private textTimer: ReturnType<typeof setTimeout> | undefined;
  private thinking = '';
  private thinkingSent = 0;
  /** One after another: a sentence must not overtake the one before it. */
  private queue: Promise<unknown> = Promise.resolve();

  constructor() {
    inject(TurnListeners).add((session, line) => this.turnLine(session, line));
    effect(() => {
      // what may be done before the phrase is over depends on the open chat's mode
      if (this.attached()) void this.post({ do: 'mode', mode: this.openChats.current().mode() }).catch(() => undefined);
    });
    void this.load().then(() => {
      const info = this.info();
      if (info?.ready && !info.running && this.settings.get('voiceAuto', false)) void this.post({ do: 'start' });
    });
    window.addEventListener('pagehide', () => {
      if (!this.attached()) return;
      const body = new Blob([JSON.stringify({ do: 'detach', name: 'window' })], { type: 'application/json' });
      navigator.sendBeacon('/api/voice', body);
    });
  }

  async load(): Promise<VoiceInfo | null> {
    const info = await this.server.get<VoiceInfo>('/api/voice').catch(() => null);
    this.info.set(info);
    return info;
  }

  setEnabled(on: boolean): void {
    void this.settings.set('voice', on);
  }

  /** Downloads the voice's packages and models (~650 MB, once); followed until done. */
  async install(): Promise<void> {
    const info = await this.post<VoiceInfo>({ do: 'install' }).catch(() => null);
    if (info) this.info.set(info);
    this.followInstall();
  }

  private followInstall(): void {
    setTimeout(async () => {
      const info = await this.load();
      if (info?.job?.busy) this.followInstall();
    }, 700);
  }


  post<T = Record<string, unknown>>(body: Record<string, unknown>): Promise<T> {
    return this.server.post<T>('/api/voice', body);
  }

  /** The wave button: a talk starts, or ends. */
  async talk(): Promise<void> {
    if (this.starting()) return this.takeBack();
    if (this.attached()) {
      this.attached.set(false);
      const answer = await this.post<{ ended?: boolean; error?: string }>({ do: 'detach', name: 'window' }).catch(
        (): { ended?: boolean; error?: string } => ({ error: '?' }),
      );
      const ended = answer.ended || answer.error;
      this.toasts.show(this.language.text(ended ? 'voice.off' : 'voice.offStays'), ended ? undefined : 5000);
      return;
    }
    if (!(await this.ready())) return;
    await this.listenFromNow();
    const answer = await this.post<{ error?: string }>({ do: 'attach', name: 'window' });
    if (answer.error) {
      this.toasts.show(answer.error === 'busy' ? this.language.text('voice.busy') : answer.error, 4000);
      return;
    }
    this.attached.set(true);
    void this.followEvents();
    void this.post({ do: 'listen' });
    this.toasts.show(this.language.text('voice.connected'));
  }

  /** The microphone button: dictation into the input; during a talk, the microphone off and on. */
  async dictate(): Promise<void> {
    if (this.starting()) return this.takeBack();
    if (this.attached()) {
      const answer = await this.post<{ error?: string }>({ do: 'mute', on: this.state() !== 'off' });
      if (answer.error) this.toasts.show(answer.error, 4000);
      return;
    }
    if (this.dictating()) {
      this.dictating.set(false);
      void this.post({ do: 'dictate', on: false });
      return;
    }
    if (!(await this.ready())) return;
    await this.listenFromNow();
    const answer = await this.post<{ error?: string }>({ do: 'dictate', on: true });
    if (answer.error) {
      this.toasts.show(answer.error, 4000);
      return;
    }
    this.dictating.set(true);
    void this.followEvents();
    this.layout.focusInput();
  }

  /** The voice is there and runs; not installed yet: Settings -> Voice opens. Started by a button, it ends with the talk. */
  private async ready(): Promise<boolean> {
    const info = await this.load();
    if (!info?.ready) {
      this.layout.openSettings('voice');
      return false;
    }
    if (info.running) return true;
    this.toasts.show(this.language.text('voice.starting'), 8000);
    this.starting.set(true);
    const answer = await this.post<{ error?: string }>({ do: 'start', session: !this.settings.get('voiceAuto', false) }).catch(
      (): { error?: string } => ({ error: '?' }),
    );
    if (!this.starting()) return false; // taken back meanwhile
    this.starting.set(false);
    if (answer.error) {
      this.toasts.show(this.language.text('voice.failed') + ': ' + answer.error, 6000);
      return false;
    }
    return true;
  }

  private takeBack(): void {
    this.starting.set(false);
    void this.post({ do: 'quit' });
    this.toasts.show(this.language.text('voice.off'));
  }

  /** From now on: the events of before are not this page's. */
  private async listenFromNow(): Promise<void> {
    const answer = await this.server.get<{ next: number }>('/api/voice-events?wait=0&from=-1').catch(() => null);
    if (answer && !this.following) this.eventsFrom = answer.next;
  }

  private async followEvents(): Promise<void> {
    if (this.following) return;
    this.following = true;
    while (this.attached() || this.dictating()) {
      try {
        const answer = await this.server.get<{ off?: boolean; next: number; events: VoiceEvent[] }>(
          `/api/voice-events?wait=${EVENTS_WAIT}&from=${this.eventsFrom}`,
        );
        if (answer.off) {
          this.lost();
          break;
        }
        this.eventsFrom = answer.next;
        answer.events.forEach((event) => this.event(event));
      } catch {
        await new Promise((done) => setTimeout(done, 1500));
      }
    }
    this.following = false;
  }

  private event(event: VoiceEvent): void {
    const session = this.turnChat ?? this.openChats.current();
    switch (event.type) {
      case 'command': // what was said: a message for the open chat
        this.hearing.set('');
        this.say(this.openChats.current(), event.message ?? '', event.text);
        break;
      case 'stop':
        this.turns.stop(session);
        break;
      case 'question': // no free slot of the model: the turn answers it after its step, as /btw
        void this.askTheTurn(session, event.question ?? '');
        break;
      case 'side': // said while the turn runs and answered by the second voice: shown, not in the history
        if (!event.passed) this.showSide(session, event.text ?? '', event.answer ?? '');
        break;
      case 'approve':
        this.server.post('/api/approve', { id: event.id, decision: event.ok ? 'allow' : 'deny' }).catch(() => undefined);
        break;
      case 'hearing': // the words of the phrase being said, so far
        if (event.dictation) this.dictateSoFar(event.text ?? '');
        else this.hearing.set(event.text ?? '');
        break;
      case 'dictation':
        this.insert(event.text ?? '');
        break;
      case 'state':
        this.state.set(event.state ?? '');
        if (this.dictating() && this.state() !== 'dictate' && this.state() !== 'speak') this.dictating.set(false);
        break;
      case 'attached':
        if (this.attached() && event.name !== 'window') this.attached.set(false);
        break;
      case 'error':
        this.toasts.show(String(event.text ?? '').split('\n').pop() ?? '', 5000);
        break;
      case 'quit':
        this.lost();
        break;
    }
  }

  private say(session: ChatSession, message: string, shown?: string): void {
    if (session.running()) this.turns.deliver(session, { text: message, shown });
    else this.turns.run(session, message, shown);
  }

  private async askTheTurn(session: ChatSession, question: string): Promise<void> {
    const answer = await this.server
      .post<{ queued?: boolean; text?: string }>('/api/btw', { session: session.id(), question, cwd: session.cwd() })
      .catch(() => ({ queued: false, text: '' }));
    if (!answer.queued) this.sendTurn('aside', { question, text: answer.text ?? '' });
  }

  private showSide(session: ChatSession, question: string, said: string): void {
    const answer = new AnswerState(true);
    answer.addText(said);
    answer.end();
    session.add({ kind: 'side', question, answer, labelKey: 'voiceSide' });
  }

  /** Dictated words go at the end of the input, a space apart from what is there. */
  /** A dictated phrase: into the input, in the place of its words so far (dictateSoFar). */
  private insert(text: string): void {
    const session = this.openChats.current();
    const now = this.dictatedBefore ?? this.drafts.of(session)().text;
    this.dictatedBefore = null;
    this.drafts.change(session, { text: joinWords(now, text) });
    this.layout.focusInput();
  }

  /** The words of a phrase being dictated, so far: in the input after what it had, replaced as they grow. */
  private dictateSoFar(words: string): void {
    const session = this.openChats.current();
    this.dictatedBefore ??= this.drafts.of(session)().text;
    this.drafts.change(session, { text: words ? joinWords(this.dictatedBefore, words) : this.dictatedBefore });
    if (!words) this.dictatedBefore = null;
  }

  private lost(): void {
    this.hearing.set('');
    this.attached.set(false);
    this.dictating.set(false);
    this.starting.set(false);
    this.state.set('');
    void this.load();
  }

  // ── the chat's turn, read aloud ──

  /** A line of a chat's turn: what the voice should say. True for the voice's own side answer (not shown in the chat). */
  private turnLine(session: ChatSession, line: TurnLine): boolean {
    if (line.type === '_start') {
      if (this.attached() && session === this.openChats.current()) {
        this.turnChat = session;
        this.sendTurn('start', { prompt: line['text'] });
      }
      return false;
    }
    if ((line.type === 'btw' || line.type === 'btw_start') && /<voice-aside /.test(String(line['question'] ?? ''))) {
      if (line.type === 'btw' && session === this.turnChat) this.sendTurn('aside', { question: line['question'], text: String(line['text'] ?? ''), stopped: !!line['stopped'] });
      return true;
    }
    if (session !== this.turnChat) return false;
    switch (line.type) {
      case 'delta':
        this.delta(line);
        break;
      case 'assistant': {
        this.flush();
        const message = (line['message'] ?? {}) as { content?: string; tool_calls?: { function?: { name?: string; arguments?: string } }[] };
        const calls = (message.tool_calls ?? []).map((call) => ({
          name: call.function?.name,
          arguments: String(call.function?.arguments ?? '').slice(0, 200),
        }));
        this.sendTurn('message', { text: String(message.content ?? ''), calls });
        break;
      }
      case 'result':
        this.sendTurn('result', { text: String(line['result'] ?? '') });
        break;
      case 'approval':
        this.flush();
        this.sendTurn('approval', { id: line['id'], tool: line['tool'], input: line['input'] ?? {} });
        break;
      case 'approval_result':
        this.sendTurn('approved');
        break;
      case '_end':
        this.flush();
        this.sendTurn('end', { error: line['error'] ? '?' : '', stopped: !!line['stopped'] });
        this.turnChat = null;
        break;
    }
    return false;
  }

  private delta(line: TurnLine): void {
    if (line['reset']) {
      this.text = '';
      this.sendTurn('reset');
    }
    // the second voice knows what the turn is thinking about
    if (line['reasoning']) {
      this.thinking = (this.thinking + String(line['reasoning'])).slice(-1500);
      if (Date.now() - this.thinkingSent > THINK_EVERY) {
        this.thinkingSent = Date.now();
        this.sendTurn('think', { text: this.thinking });
        this.thinking = '';
      }
    }
    if (line['text'] && !line['reset']) {
      this.text += String(line['text']);
      this.textTimer ??= setTimeout(() => this.flush(), TEXT_EVERY);
    }
  }

  private flush(): void {
    clearTimeout(this.textTimer);
    this.textTimer = undefined;
    if (this.text) {
      this.sendTurn('delta', { text: this.text });
      this.text = '';
    }
  }

  private sendTurn(phase: string, more: Record<string, unknown> = {}): void {
    this.queue = this.queue.then(() => this.post({ do: 'turn', phase, ...more })).catch(() => undefined);
  }
}
