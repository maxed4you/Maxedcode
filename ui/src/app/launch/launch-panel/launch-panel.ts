import { Component, computed, inject } from '@angular/core';
import { contextLabel, shortModelName } from '../../agent-settings/model-names';
import { Dialogs } from '../../desktop/dialogs';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { Icon } from '../../shared/icon/icon';
import { SettingsTab } from '../../settings/interfaces/settings-tab';
import { SettingsGroup } from '../../settings/settings-group/settings-group';
import { SettingsTabs } from '../../settings/settings-tabs/settings-tabs';
import { Toasts } from '../../shared/toast/toasts';
import { EngineForm } from '../engine-form/engine-form';
import { LaunchRecent } from '../interfaces/launch-recent';
import { LaunchServer } from '../interfaces/launch-server';
import { LaunchJob } from '../launch-job/launch-job';
import { Launcher } from '../launcher';
import { ModelList } from '../model-list/model-list';
import { pickOf } from '../pick-of';
import { ProgramState } from '../program-state/program-state';
import { RunningRow } from '../running-row/running-row';
import { StartSettings } from '../start-settings/start-settings';
import { WayForm } from '../way-form/way-form';
import { WayList } from '../way-list/way-list';
import { waysListed } from '../ways-listed';

/**
 * Start models on this PC: the last starts (one click each), the programs as tabs (a light: runs, installed,
 * missing), and for the one shown a card each: its state, how it starts, the model, the settings of the start; and
 * the one Start button with what it would start.
 */
@Component({
  imports: [EngineForm, Icon, LanguagePipe, LaunchJob, ModelList, ProgramState, RunningRow, SettingsGroup, SettingsTabs, StartSettings, WayForm, WayList],
  selector: 'mx-launch-panel',
  styleUrl: './launch-panel.scss',
  templateUrl: './launch-panel.html',
})
export class LaunchPanel {
  protected readonly launcher = inject(Launcher);
  private readonly language = inject(Language);
  private readonly dialogs = inject(Dialogs);
  private readonly toasts = inject(Toasts);

  protected readonly data = this.launcher.data;
  protected readonly server = this.launcher.shown;
  /** The programs as tabs: running ones first, then installed, "other", missing; "other" only with something in it. */
  protected readonly tabs = computed<SettingsTab[]>(() => {
    const rank = (s: LaunchServer) => (s.running ? 0 : s.kind === 'other' ? 2 : s.installed ? 1 : 3);
    return (this.data()?.servers ?? [])
      .filter((s) => s.kind !== 'other' || s.running || s.ways.length)
      .map((s, n) => ({ s, n }))
      .sort((a, b) => rank(a.s) - rank(b.s) || a.n - b.n)
      .map(({ s }) => ({
        key: s.kind,
        label: s.kind === 'other' ? this.language.text('otherKind') : s.label,
        light: s.running ? 'ok' : s.kind === 'other' ? undefined : s.installed ? 'off' : 'none',
        title: this.programTitle(s),
      }));
  });
  /** "other": the servers that run besides the one its state line is about. */
  protected readonly othersRunning = computed(() => {
    const server = this.server();
    return server?.kind === 'other' ? (server.running_list ?? []).filter((one) => one.base !== server.base) : [];
  });
  /** The program is not on this PC and has no way to start. */
  protected readonly missing = computed(() => {
    const server = this.server();
    return !!server && !server.installed && !server.ways.length;
  });
  protected readonly chosen = computed(() => {
    const server = this.server();
    return server ? pickOf(server, this.launcher.picks()[server.kind]) : null;
  });
  protected readonly listed = computed(() => !!this.server() && waysListed(this.server()!));
  protected readonly builtin = computed(() => this.chosen()?.wayObject?.type === 'builtin');
  protected readonly editingWay = computed(() => this.launcher.wayDraft()?.kind === this.server()?.kind);
  /** The model and context asked for are loaded already: nothing to start. */
  protected readonly alreadyRunning = computed(() => {
    const server = this.server();
    const chosen = this.chosen();
    const ctx = server?.loaded?.ctx;
    return !!(this.builtin() && server?.running && chosen?.model?.loaded && (!ctx || ctx === chosen.ctx));
  });
  /** A llama-server started by hand holds its port: nothing here closes it. */
  protected readonly blocked = computed(() => {
    const server = this.server();
    return !!server && server.running && !server.by_app && server.kind === 'llamacpp';
  });
  protected readonly note = computed(() => {
    if (this.blocked()) return this.language.text('byHandBlocked');
    const ours = this.data()?.ours;
    if (ours && ours.kind !== this.server()?.kind && !this.launcher.busy()) {
      return this.language.text('willClose').replace('{x}', ours.label || ours.kind);
    }
    return '';
  });
  /** What Start would start: the model and its context, or the way with its own. */
  protected readonly picked = computed(() => {
    const chosen = this.chosen();
    if (!this.builtin()) return chosen?.wayObject?.name ?? '';
    return chosen?.model ? chosen.model.name + ' · ' + contextLabel(chosen.ctx) : '';
  });
  protected readonly findTitle = computed(() =>
    this.launcher.finding() ? this.language.text('findBusy') : this.language.text('findPrograms') + '. ' + this.language.text('findSub'),
  );
  protected readonly startKey = computed(() => (this.alreadyRunning() ? 'runActive' : this.server()?.running ? 'runRestart' : 'runStart'));
  protected readonly canStart = computed(
    () => !this.launcher.busy() && !this.alreadyRunning() && !!this.chosen()?.wayObject && (!this.builtin() || !!this.chosen()?.model) && !this.blocked(),
  );

  private programTitle(server: LaunchServer): string {
    if (server.kind === 'other') return this.language.text('about_other');
    return this.language.text(server.running ? 'runRunning' : server.installed ? 'runOff' : 'runNotInstalled');
  }

  protected recentName(recent: LaunchRecent): string {
    return recent.model ? shortModelName(recent.model) : recent.name || recent.label;
  }

  protected recentAbout(recent: LaunchRecent): string {
    const program = this.recentName(recent) === recent.label ? '' : recent.label;
    return [program, recent.ctx ? contextLabel(recent.ctx) : ''].filter(Boolean).join(' · ');
  }

  protected addEngine(): void {
    this.launcher.engineForm.set({ step: 'pick' });
    this.launcher.wayDraft.set(null);
  }

  protected show(kind: string): void {
    this.launcher.shownKind.set(kind);
    this.launcher.wayDraft.set(null);
    this.launcher.engineForm.set(null);
  }

  protected startAgain(recent: LaunchRecent): void {
    const server = this.data()?.servers.find((s) => s.kind === recent.kind);
    this.launcher.shownKind.set(recent.kind);
    this.launcher.engineForm.set(null);
    this.launcher.choose(recent.kind, { way: recent.way, model: recent.model, ctx: recent.ctx });
    void this.launcher.act({ do: 'start', kind: recent.kind, way: recent.way, model: recent.model, ctx: recent.ctx, opts: recent.model && server ? server.opts : null });
  }

  protected start(): void {
    const server = this.server()!;
    const chosen = this.chosen()!;
    const builtin = this.builtin();
    void this.launcher.act({
      do: 'start',
      kind: server.kind,
      way: chosen.way,
      model: builtin && chosen.model ? chosen.model.id : null,
      ctx: builtin ? chosen.ctx : null,
      opts: builtin ? chosen.opts : null,
    });
  }

  protected addWay(): void {
    this.launcher.wayDraft.set({ kind: this.server()!.kind, name: '', command: '', base: '' });
  }

  protected download(): void {
    window.open(this.server()!.download, '_blank', 'noopener,noreferrer');
  }

  /** "Where is it…": the user points at the program's file (llama-server.exe, ollama.exe, lms.exe). */
  protected async whereIsIt(): Promise<void> {
    const [path] = await this.dialogs.pickFiles('');
    if (!path) return;
    const answer = await this.launcher.change({ do: 'path', kind: this.server()!.kind, path });
    if (answer.error) this.toasts.show(this.language.text('whereWrong'), 4000);
  }
}
