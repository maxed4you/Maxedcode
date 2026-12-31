import { Component, OnInit, computed, inject, linkedSignal, signal } from '@angular/core';
import { FormField, form } from '@angular/forms/signals';
import { AgentSettings } from '../../agent-settings/agent-settings';
import { FoundServer } from '../../agent-settings/interfaces/found-server';
import { RecentServer } from '../../agent-settings/interfaces/recent-server';
import { ModelServers } from '../../agent-settings/model-servers';
import { shortAddress } from '../../agent-settings/model-names';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { Launcher } from '../../launch/launcher';
import { Layout } from '../../layout/layout';
import { PasteButton } from '../../shared/paste-button/paste-button';
import { PickButton } from '../../shared/pick-button/pick-button';
import { ConnectionNow } from '../connection-now/connection-now';
import { SectionHead } from '../section-head/section-head';
import { ServerRow } from '../server-row/server-row';
import { SettingRow } from '../setting-row/setting-row';
import { SettingsGroup } from '../settings-group/settings-group';
import { SettingsTabs } from '../settings-tabs/settings-tabs';

/** An address without its scheme, trailing slashes and "/v1", lower case: two spellings of one server match. */
function sameServer(a: string, b: string): boolean {
  const key = (url: string) => String(url ?? '').replace(/^https?:[/][/]/, '').replace(/[/]+$/, '').replace(/[/]v1$/, '').toLowerCase();
  return !!a && key(a) === key(b);
}

/**
 * Settings -> Connection: which model server the agent talks to. A tab for each place a
 * model can be: this PC (and, when asked, the network), one click each; an address typed by hand, with the last ones;
 * a cloud API with its provider, key and model.
 */
@Component({
  imports: [ConnectionNow, FormField, LanguagePipe, PasteButton, PickButton, SectionHead, ServerRow, SettingRow, SettingsGroup, SettingsTabs],
  selector: 'mx-connection-section',
  styleUrl: './connection-section.scss',
  templateUrl: './connection-section.html',
})
export class ConnectionSection implements OnInit {
  private readonly agentSettings = inject(AgentSettings);
  private readonly language = inject(Language);
  private readonly launcher = inject(Launcher);
  private readonly layout = inject(Layout);
  protected readonly servers = inject(ModelServers);

  protected readonly answer = this.agentSettings.answer;
  protected readonly address = this.agentSettings.address;
  protected readonly shortAddress = shortAddress;

  /** Servers that run, here and on the network. */
  protected readonly running = computed(() => {
    const network = this.servers.onNetwork();
    return [...(this.servers.found() ?? []), ...(Array.isArray(network) ? network : [])].filter((server) => server.running);
  });
  /** Installed here, not running: shown so it is clear what this PC has (nothing is started from here). */
  protected readonly stopped = computed(() => (this.servers.found() ?? []).filter((server) => !server.running));
  protected readonly networkEmpty = computed(() => {
    const network = this.servers.onNetwork();
    return Array.isArray(network) && !network.length;
  });

  // ── an address typed by hand ──
  protected readonly typed = signal({ address: '' });
  protected readonly typedForm = form(this.typed);
  protected readonly addressNote = signal('');

  // ── a cloud: provider, key, model ──
  private readonly saved = computed(() => {
    const values = this.answer()?.values ?? {};
    return { base_url: String(values['base_url'] ?? ''), api_key: '', model: String(values['model'] ?? '') };
  });
  protected readonly cloud = linkedSignal(() => this.saved());
  protected readonly cloudForm = form(this.cloud);
  protected readonly cloudStatus = signal('');
  protected readonly clouds = computed(() => this.answer()?.server.clouds ?? []);
  protected readonly providerOptions = computed(() => [
    { value: '', label: '—' },
    ...this.clouds().map(([name, url]) => ({ value: url, label: name })),
  ]);
  /** The provider picked: the cloud whose address is in the form. */
  protected readonly provider = computed(() => this.clouds().find(([, url]) => sameServer(url, this.cloud().base_url))?.[1] ?? '');
  /** The provider picked is the one in use: only then do its model list and its saved key mean anything. */
  protected readonly providerInUse = computed(() => !!this.provider() && sameServer(this.provider(), this.address()));
  protected readonly modelOptions = computed(() => {
    const models = [...(this.answer()?.server.models ?? [])];
    const saved = this.saved().model;
    if (saved && !models.includes(saved)) models.unshift(saved);
    return [{ value: '', label: this.language.text('modelPick') }, ...models.map((model) => ({ value: model, label: model }))];
  });
  protected readonly keyPlaceholder = computed(() => {
    const server = this.answer()?.server;
    if (this.provider() && !this.providerInUse()) return this.language.text('keyNew');
    return server?.has_key ? this.language.text('keySaved') + (server.key_end ? ' …' + server.key_end : '') : this.language.text('keyNone');
  });
  protected readonly cloudChanged = computed(() => {
    const now = this.cloud();
    const saved = this.saved();
    return now.base_url !== saved.base_url || now.model !== saved.model || !!now.api_key;
  });

  /** Where a model can be: a tab each. The one asked for is shown, else the one that is used now. */
  protected readonly tabs = computed(() => [
    { key: 'here', label: this.language.text('foundHead') },
    { key: 'address', label: this.language.text('addrTab') },
    { key: 'cloud', label: this.language.text('cloudHead') },
  ]);
  private readonly cloudInUse = computed(() => this.clouds().some(([, url]) => sameServer(url, this.address())));
  protected readonly shown = linkedSignal(() => this.layout.settingsTab() || (this.cloudInUse() ? 'cloud' : 'here'));

  ngOnInit(): void {
    if (!this.servers.found()) void this.servers.scan();
  }

  protected isCurrent(server: FoundServer): boolean {
    return sameServer(server.base, this.address());
  }

  /** Not running: Start models, at that program. */
  protected startIt(server: FoundServer): void {
    this.launcher.shownKind.set(server.kind ?? '');
    this.layout.openSettings('launch');
  }

  protected pasteKey(key: string): void {
    this.cloud.update((now) => ({ ...now, api_key: key }));
  }

  /** The servers of the other computers: found, they are in the first tab, one click each. */
  protected async lookOnNetwork(): Promise<void> {
    await this.servers.scanNetwork();
    this.shown.set('here');
  }

  protected recentName(recent: RecentServer): string {
    return recent.label && recent.label !== 'OpenAI-compatible server' ? recent.label : this.language.text('ownServer');
  }

  protected async connectTyped(): Promise<void> {
    const address = this.typed().address.trim();
    if (!address) return;
    this.addressNote.set(this.language.text('addrTrying'));
    const ok = await this.servers.connectToAddress(address);
    this.addressNote.set(ok ? '' : this.language.text('addrFail'));
  }

  /** A recent local server connects again; a recent cloud goes into the cloud form (it needs its key). */
  protected useRecent(recent: RecentServer): void {
    if (recent.cloud) {
      this.cloud.update((now) => ({ ...now, base_url: recent.base_url, model: recent.model ?? now.model }));
      this.shown.set('cloud');
      return;
    }
    this.agentSettings.save({ base_url: recent.base_url, server: recent.server ?? null, model: recent.model ?? null }).catch(() => undefined);
  }

  protected pickProvider(url: string): void {
    // another provider's model is not offered: the model goes back to the saved one
    this.cloud.update((now) => ({ ...now, base_url: url || this.saved().base_url, model: this.saved().model }));
  }

  protected async saveCloud(): Promise<void> {
    const now = this.cloud();
    const saved = this.saved();
    const body: Record<string, string | null> = {};
    if (now.base_url !== saved.base_url) body['base_url'] = now.base_url || null;
    if (now.model !== saved.model) body['model'] = now.model || null;
    if (now.api_key) body['api_key'] = now.api_key;
    const answer = await this.agentSettings.save(body).catch((error) => ({ error: String(error.message ?? error) }));
    this.cloudStatus.set(answer.error || this.language.text('saved'));
  }
}
