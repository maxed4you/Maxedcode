import { Component, computed, effect, inject, signal, untracked } from '@angular/core';
import { FormField, form } from '@angular/forms/signals';
import { AgentSettings } from '../../agent-settings/agent-settings';
import { FoundServer } from '../../agent-settings/interfaces/found-server';
import { RecentServer } from '../../agent-settings/interfaces/recent-server';
import { ModelServers } from '../../agent-settings/model-servers';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { Layout } from '../../layout/layout';
import { ServerApi } from '../../server/server-api';
import { Icon } from '../../shared/icon/icon';

/**
 * The first start (a git clone opened as the window, no model server set up yet): which model server to use. The
 * last ones used, the ones found on this PC (one that runs is the main choice), or an address typed by hand.
 */
@Component({
  imports: [FormField, Icon, LanguagePipe],
  selector: 'mx-setup-dialog',
  styleUrl: './setup-dialog.scss',
  templateUrl: './setup-dialog.html',
  host: { '(document:keydown.escape)': 'open.set(false)' },
})
export class SetupDialog {
  private readonly agentSettings = inject(AgentSettings);
  private readonly server = inject(ServerApi);
  private readonly language = inject(Language);
  private readonly layout = inject(Layout);
  protected readonly servers = inject(ModelServers);

  /** Open (kept in Layout: the panel's own browser hides while it is). */
  protected readonly open = this.layout.setupOpen;
  protected readonly note = signal('');
  /** A server being started from here (its kind). */
  protected readonly starting = signal('');
  protected readonly typed = signal({ address: '' });
  protected readonly typedForm = form(this.typed);

  protected readonly recent = computed(() => this.agentSettings.modelServer()?.recent ?? []);
  /** The one filled button: the first server that runs, else (with nothing running) the first found if none was used. */
  protected readonly main = computed(() => {
    const found = this.servers.found() ?? [];
    return found.find((s) => s.running) ?? (this.recent().length ? null : (found[0] ?? null));
  });

  constructor() {
    // shown once, when the settings say no model server was set up
    effect(() => {
      if (!this.agentSettings.answer()?.setup_needed) return;
      untracked(() => {
        if (this.open()) return;
        this.open.set(true);
        void this.servers.scan();
      });
    });
  }

  protected about(found: FoundServer): string {
    const t = (key: string) => this.language.text(key);
    if (!found.running) return t('setupInstalled') + ' · ' + found.base;
    const models = found.models ?? [];
    const model = found.loaded || (models.length === 1 ? models[0] : models.length + ' ' + t('setupModels'));
    return t('setupRunning') + ': ' + model + (found.ctx ? ' · ' + found.ctx + ' ' + t('tokens') : '') + ' · ' + found.base;
  }

  protected name(found: FoundServer): string {
    return found.label === 'OpenAI-compatible server' ? this.language.text('ownServer') : found.label;
  }

  protected use(found: FoundServer): void {
    void this.save(found.base, found.kind, this.pinnedModel(found));
  }

  /** A recent local server is used again; a cloud needs its key: Settings -> Connection opens. */
  protected useRecent(recent: RecentServer): void {
    if (!recent.cloud) {
      void this.save(recent.base_url, recent.server ?? '', recent.model ?? null);
      return;
    }
    this.open.set(false);
    this.layout.openSettings('conn');
  }

  protected async start(found: FoundServer): Promise<void> {
    this.starting.set(found.kind);
    const answer = await this.server.post<{ base?: string }>('/api/servers', { start: found.kind }).catch(() => ({ base: undefined }));
    this.starting.set('');
    if (answer.base) void this.save(answer.base, found.kind, null);
    else this.note.set(this.language.text('setupNoStart') + (found.how ?? ''));
  }

  protected useTyped(): void {
    let address = this.typed().address.trim();
    if (!address) return;
    if (!/^https?:\/\//i.test(address)) address = 'http://' + address;
    if (!/\/v1\/?$/.test(address) && !/:\/\/[^/]+\/./.test(address)) address = address.replace(/\/$/, '') + '/v1';
    void this.save(address, '', null);
  }

  /** LM Studio and Ollama list every downloaded model: the loaded one is pinned (another makes them load it). */
  private pinnedModel(found: FoundServer): string | null {
    const models = found.models ?? [];
    return models.length > 1 && (found.kind === 'lmstudio' || found.kind === 'ollama') ? found.loaded || models[0] : null;
  }

  private async save(base: string, kind: string, model: string | null): Promise<void> {
    const body: Record<string, unknown> = { base_url: base, server: kind || null };
    if (model) body['model'] = model;
    const answer = await this.agentSettings.save(body).catch((error) => ({ error: String(error.message ?? error) }));
    if (answer.error) this.note.set(answer.error);
    else this.open.set(false);
  }
}
