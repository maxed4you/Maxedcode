import { Service, computed, inject, signal } from '@angular/core';
import { AgentSettings } from '../agent-settings/agent-settings';
import { SERVER_KINDS } from '../agent-settings/constants/server-kinds';
import { contextLabel, shortAddress } from '../agent-settings/model-names';
import { Language } from '../language/language';
import { ServerApi } from '../server/server-api';
import { Toasts } from '../shared/toast/toasts';
import { EngineFormState } from './interfaces/engine-form-state';
import { LaunchAnswer } from './interfaces/launch-answer';
import { LaunchJob } from './interfaces/launch-job';
import { LaunchPick } from './interfaces/launch-pick';
import { LaunchServer } from './interfaces/launch-server';
import { WayDraft } from './interfaces/way-draft';

const JOB_EVERY = 1000; // ms between two looks at a running start
const LOCAL_ADDRESS = /^https?:[/][/](127\.0\.0\.1|localhost|\[::1\])[:/]/i;

/**
 * Running a model on this PC (agent/maxedcode/models/launch.py and engines.py): the programs found here, the way each
 * starts, a model and a context, Start and Stop with the start's progress, own ways and own engines. Starting is
 * optional: a server started by hand is used just the same.
 */
@Service()
export class Launcher {
  private readonly server = inject(ServerApi);
  private readonly agentSettings = inject(AgentSettings);
  private readonly language = inject(Language);
  private readonly toasts = inject(Toasts);
  private timer: ReturnType<typeof setInterval> | undefined;
  private followedFrom = '';
  /** A message that waits for the model: called once when a start has succeeded. */
  private waiting: (() => void) | null = null;
  private lookedOnDisks = false;

  /** null while it looks. */
  readonly data = signal<LaunchAnswer | null>(null);
  readonly job = signal<LaunchJob | null>(null);
  /** "Find programs" looks through the disks now. */
  readonly finding = signal(false);
  /** The program shown (its kind); '' = the one the agent uses, else one that runs, else the last started. */
  readonly shownKind = signal('');
  /** What is chosen per program and not started yet. */
  readonly picks = signal<Record<string, LaunchPick>>({});
  readonly wayDraft = signal<WayDraft | null>(null);
  readonly engineForm = signal<EngineFormState | null>(null);

  readonly busy = computed(() => !!this.job() && this.job()!.result === null);
  readonly shown = computed<LaunchServer | null>(() => {
    const list = this.data()?.servers ?? [];
    const kind = (k: string | undefined) => list.find((s) => s.kind === k);
    const inUse = this.agentSettings.modelServer()?.kind;
    return (
      kind(this.shownKind()) ??
      list.find((s) => s.kind === inUse && s.installed) ??
      list.find((s) => s.running) ??
      kind(this.data()?.last) ??
      list.find((s) => s.installed) ??
      list[0] ??
      null
    );
  });

  async load(): Promise<void> {
    const answer = await this.server.get<LaunchAnswer>('/api/launch').catch(() => null);
    this.data.set(answer ?? { servers: [], job: null, recent: [], ours: null, last: '', searched: true, error: 'no answer' });
    this.job.set(answer?.job ?? null);
    if (this.busy()) this.follow();
    void this.followTheOnlyServer();
    // the disks are looked through once by themselves: an engine nobody can name a place for shows up at once
    if (answer && !answer.searched && !this.lookedOnDisks) {
      this.lookedOnDisks = true;
      void this.findPrograms(false);
    }
  }

  choose(kind: string, change: LaunchPick): void {
    this.picks.update((all) => ({ ...all, [kind]: { ...all[kind], ...change } }));
  }

  /** Runs `then` once the next start has succeeded (null: nothing waits any more). */
  whenStarted(then: (() => void) | null): void {
    this.waiting = then;
  }

  /** Start, stop or cancel: { do: 'start', kind, way, model, ctx, opts } ... Its progress is followed. */
  async act(change: Record<string, unknown>): Promise<void> {
    const answer = await this.server.post<{ job?: LaunchJob }>('/api/launch', change).catch(() => ({ job: undefined }));
    if (answer.job?.error) {
      this.toasts.show(answer.job.error, 4000);
      return;
    }
    this.job.set(answer.job ?? null);
    this.follow();
  }

  /** A change of the lists: way-save, way-remove, engine-save, engine-remove, inspect, remember, path, gguf-dir; before: a fresh look. */
  async change(change: Record<string, unknown>): Promise<LaunchAnswer> {
    const answer = await this.server
      .post<LaunchAnswer>('/api/launch', change)
      .catch((): LaunchAnswer => ({ error: this.language.text('opFailed') }) as LaunchAnswer);
    if (answer.servers) this.data.set({ ...answer, job: this.job() });
    return answer;
  }

  /** What a program file, start script or folder is (an engine to add): the form goes on to its next step. */
  async inspect(path: string): Promise<void> {
    if (!path) return;
    this.engineForm.set({ step: 'pick', path, busy: true });
    const answer = await this.change({ do: 'inspect', path });
    if (!this.engineForm()) return;
    if (answer.choices) this.engineForm.set({ step: 'choose', path, choices: answer.choices });
    else if (answer.engine) this.engineForm.set({ step: 'edit', engine: answer.engine, known: answer.known, models: answer.models });
    else this.engineForm.set({ step: 'pick', path, error: answer.error || this.language.text('opFailed') });
  }

  /** An engine is saved, or a running server remembered (its start read from its process): it is shown. */
  async saveEngine(change: Record<string, unknown>): Promise<void> {
    const answer = await this.change(change);
    if (answer.error || !answer.added) {
      const error = answer.error || this.language.text('opFailed');
      this.engineForm.update((form) => ({ ...(form ?? { step: 'pick' as const }), error, busy: false }));
      if (!this.engineForm()?.engine) this.toasts.show(error, 4000);
      return;
    }
    const added = answer.added;
    this.engineForm.set(null);
    this.shownKind.set(added);
    this.picks.update((all) => Object.fromEntries(Object.entries(all).filter(([kind]) => kind !== added)));
  }

  /** Looks through this PC's disks for llama-server, Ollama, LM Studio, Basalt, KoboldCpp and model folders. */
  async findPrograms(say = true): Promise<void> {
    this.finding.set(true);
    const answer = await this.server.get<LaunchAnswer>('/api/launch?find=1').catch(() => null);
    this.finding.set(false);
    if (!answer?.servers) return;
    this.data.set({ ...answer, job: this.job() });
    if (!say) return;
    const names = [
      ...Object.keys(answer.found ?? {}).map((kind) => SERVER_KINDS[kind] ?? kind),
      ...answer.servers.filter((s) => s.engine?.auto).map((s) => s.label),
    ];
    this.toasts.show(names.length ? this.language.text('findFound') + ': ' + names.join(', ') : this.language.text('findNone'), 4000);
  }

  /** The agent works with a server that runs here from now on. */
  async useServer(server: LaunchServer): Promise<void> {
    const pinned = server.kind === 'lmstudio' || server.kind === 'ollama' ? server.loaded?.model || null : null;
    const answer = await this.agentSettings
      .save({ base_url: server.base, server: server.kind === 'other' || server.engine ? null : server.kind, model: pinned })
      .catch((error) => ({ error: String(error.message ?? error) }));
    if (answer.error) this.toasts.show(answer.error, 4000);
  }

  isCurrent(server: LaunchServer): boolean {
    const used = this.agentSettings.address().replace(/\/+$/, '').toLowerCase();
    return !!used && used === server.base.replace(/\/+$/, '').toLowerCase();
  }

  /** A start or stop runs: looked at once a second until it ends; then the lists and the agent's settings again. */
  private follow(): void {
    if (this.timer) return;
    this.timer = setInterval(async () => {
      const answer = await this.server.get<{ job: LaunchJob | null }>('/api/launch?job=1').catch(() => null);
      if (!answer) return;
      this.job.set(answer.job);
      const job = answer.job;
      if (job && job.result === null) return;
      clearInterval(this.timer);
      this.timer = undefined;
      if (job?.result) this.sayHowItEnded(job);
      await Promise.allSettled([this.load(), this.agentSettings.load()]);
      if (job?.do === 'start' && job.result?.ok) {
        const then = this.waiting;
        this.waiting = null;
        then?.();
      }
    }, JOB_EVERY);
  }

  private sayHowItEnded(job: LaunchJob): void {
    const result = job.result!;
    const t = (key: string) => this.language.text(key);
    if (!result.ok) return;
    if (job.do !== 'start') this.toasts.show(t('runStopped'), 2500);
    else if (result.saved === false) this.toasts.show(t('runNotSaved'), 6000);
    else {
      const what = [result.model || job.model || '', result.ctx ? contextLabel(result.ctx) : '', shortAddress(result.base ?? '')];
      this.toasts.show(t('runDone') + ': ' + what.filter(Boolean).join(' · '), 4000);
    }
  }

  /**
   * The agent's server on this PC does not answer and exactly one other one runs here (started from its own window,
   * a script, the tray): the agent follows it, once per address, and says so.
   */
  private async followTheOnlyServer(): Promise<void> {
    const settings = this.agentSettings.answer();
    const address = this.agentSettings.address();
    if (!settings || settings.server.online || this.busy() || settings.setup_needed) return;
    if (!LOCAL_ADDRESS.test(address) || this.followedFrom === address) return;
    const running = (this.data()?.servers ?? []).filter((s) => s.running);
    if (running.length !== 1) return;
    this.followedFrom = address;
    const only = running[0];
    const loadsOnAsk = only.kind === 'lmstudio' || only.kind === 'ollama';
    if (loadsOnAsk && !only.loaded?.model) return;
    await this.useServer(only);
    const text = this.language.text('followed').replace('{new}', only.label).replace('{old}', SERVER_KINDS[settings.server.kind] || address);
    this.toasts.show(text, 6000);
  }
}
