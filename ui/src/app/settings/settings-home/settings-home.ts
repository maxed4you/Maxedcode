import { Component, computed, inject } from '@angular/core';
import { AgentSettings } from '../../agent-settings/agent-settings';
import { shortModelName } from '../../agent-settings/model-names';
import { Appearance } from '../../appearance/appearance';
import { fitEffort } from '../../chat/composer/fit-effort';
import { FolderCli } from '../../cli/folder-cli';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { Layout } from '../../layout/layout';
import { Icon } from '../../shared/icon/icon';
import { Voice } from '../../voice/voice';
import { SETTINGS_PARTS } from '../constants/settings-sections';

/** The map of the settings: every section with what is in it and, where it says something, how it is set now. */
@Component({
  imports: [Icon, LanguagePipe],
  selector: 'mx-settings-home',
  styleUrl: './settings-home.scss',
  templateUrl: './settings-home.html',
})
export class SettingsHome {
  protected readonly layout = inject(Layout);
  private readonly agentSettings = inject(AgentSettings);
  private readonly appearance = inject(Appearance);
  private readonly folderCli = inject(FolderCli);
  private readonly language = inject(Language);
  private readonly voice = inject(Voice);

  /** Two columns: the window and the model, the agent and the rest. */
  protected readonly columns = [SETTINGS_PARTS.slice(0, 2), SETTINGS_PARTS.slice(2)];

  protected readonly now = computed<Record<string, string>>(() => {
    const t = (key: string) => this.language.text(key);
    const lists = this.folderCli.data();
    const count = (list: unknown[] | undefined) => (list?.length ? String(list.length) : '');
    const model = this.agentSettings.model();
    const online = this.agentSettings.modelServer()?.online;
    return {
      general: t(this.appearance.theme()),
      conn: online ? (model && model !== 'local' ? shortModelName(model) : t('connected')) : t('nowOff'),
      answers: t('effort.' + fitEffort(this.agentSettings.defaultEffort(), this.agentSettings.efforts())),
      mcp: count(lists?.mcp),
      hooks: count(lists?.hooks),
      perms: count([...(lists?.rules.allow ?? []), ...(lists?.rules.ask ?? []), ...(lists?.rules.deny ?? [])]),
      voice: t(this.voice.enabled() ? 'setOn' : 'setOff'),
    };
  });
}
