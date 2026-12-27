import { Component, computed, inject } from '@angular/core';
import { AgentSettings } from '../../agent-settings/agent-settings';
import { Appearance } from '../../appearance/appearance';
import { Theme } from '../../appearance/interfaces/theme';
import { Dialogs } from '../../desktop/dialogs';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { Projects } from '../../projects/projects';
import { Icon } from '../../shared/icon/icon';
import { PickButton } from '../../shared/pick-button/pick-button';
import { Toasts } from '../../shared/toast/toasts';
import { ToggleSwitch } from '../../shared/toggle-switch/toggle-switch';
import { Updates } from '../../update/updates';
import { Voice } from '../../voice/voice';
import { WindowSettings } from '../../window-settings/window-settings';
import { SectionHead } from '../section-head/section-head';
import { SettingRow } from '../setting-row/setting-row';

const MODES = ['manual', 'accept-edits', 'auto', 'plan'];
const THEMES: { theme: Theme; icon: string }[] = [
  { theme: 'light', icon: 'sun' },
  { theme: 'dark', icon: 'moon' },
  { theme: 'system', icon: 'monitor' },
];

/** Settings -> General: the chats folder, the default mode, web search, language, theme, font size, updates. */
@Component({
  selector: 'mx-general-section',
  imports: [Icon, LanguagePipe, PickButton, SectionHead, SettingRow, ToggleSwitch],
  templateUrl: './general-section.html',
  styleUrl: './general-section.scss',
})
export class GeneralSection {
  protected readonly projects = inject(Projects);
  protected readonly appearance = inject(Appearance);
  protected readonly language = inject(Language);
  protected readonly updates = inject(Updates);
  protected readonly voice = inject(Voice);
  private readonly settings = inject(WindowSettings);
  private readonly agentSettings = inject(AgentSettings);
  private readonly dialogs = inject(Dialogs);
  private readonly toasts = inject(Toasts);

  protected readonly themes = THEMES;
  protected readonly modeOptions = computed(() => MODES.map((mode) => ({ value: mode, label: this.language.text('mode.' + mode) })));
  protected readonly mode = computed(() => this.settings.get<string>('mode', 'plan'));
  protected readonly languageOptions = computed(() => this.language.choices().map((choice) => ({ value: choice.code, label: choice.name })));
  protected readonly engineOptions = computed(() =>
    (this.agentSettings.answer()?.search_engines ?? []).map((engine) => ({ value: engine, label: this.language.text('searchEngine_' + engine) })),
  );
  protected readonly engine = computed(() => String(this.agentSettings.answer()?.values['web_search'] || 'auto'));

  /** The line under the version: what the updates are doing. */
  protected readonly updateNote = computed(() => {
    const info = this.updates.info();
    if (!info) return '';
    const t = (key: string) => this.language.text(key);
    if (!info.installed) return t('updNoInstall');
    if (info.ready) return info.ready + ' ' + t(info.auto ? 'updReady' : 'updReadyOff');
    if (info.error) return info.error;
    if (info.newer) return t('updNewer') + info.latest;
    return info.latest ? t('updUpToDate') : '';
  });

  protected setMode(mode: string): void {
    void this.settings.set('mode', mode);
  }

  protected setEngine(engine: string): void {
    this.agentSettings.save({ web_search: engine === 'auto' ? null : engine }).catch(() => undefined);
  }

  protected setFontSize(value: string): void {
    this.appearance.setFontSize(Number(value));
  }

  protected async changeWorkspace(): Promise<void> {
    const picked = await this.dialogs.pickFolder(this.projects.workspace(), this.language.text('sharedFolder'));
    if (!picked) return;
    await this.projects.changeWorkspace(picked).catch((error) => this.toasts.show(String(error.message ?? error)));
  }

  protected openWorkspace(): void {
    this.projects.openInFileManager(this.projects.workspace());
  }

  protected async setAutoUpdate(on: boolean): Promise<void> {
    await this.agentSettings.save({ auto_update: on ? null : false }).catch(() => undefined);
    await this.updates.load(false);
  }
}
