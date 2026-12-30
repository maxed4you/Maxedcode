import { Component, computed, inject, input } from '@angular/core';
import { AgentSettings } from '../../agent-settings/agent-settings';
import { SERVER_KINDS } from '../../agent-settings/constants/server-kinds';
import { contextLabel, shortAddress, shortModelName } from '../../agent-settings/model-names';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { Layout } from '../../layout/layout';
import { LinkLine } from '../link-line/link-line';

/** "The agent works with: LM Studio · qwen3 · 32K": the first thing on the model settings. */
@Component({
  selector: 'mx-connection-now',
  imports: [LanguagePipe, LinkLine],
  templateUrl: './connection-now.html',
  styleUrl: './connection-now.scss',
})
export class ConnectionNow {
  private readonly agentSettings = inject(AgentSettings);
  private readonly language = inject(Language);
  protected readonly layout = inject(Layout);

  /** Shows a button to the connection settings (on the other model sections). */
  readonly withChange = input(false);

  protected readonly online = computed(() => !!this.agentSettings.modelServer()?.online);
  protected readonly local = computed(() => this.agentSettings.modelServer()?.local !== false);
  protected readonly what = computed(() => {
    const server = this.agentSettings.modelServer();
    const model = this.agentSettings.model();
    return [
      SERVER_KINDS[server?.kind ?? ''] || this.language.text('localServer'),
      model && model !== 'local' ? shortModelName(model) : '',
      server?.online && server.ctx ? contextLabel(server.ctx) : '',
    ]
      .filter(Boolean)
      .join(' · ');
  });
  protected readonly where = computed(() => {
    const server = this.agentSettings.modelServer();
    const t = (key: string) => this.language.text(key);
    return (
      t('addrFrom') + ' ' + shortAddress(this.agentSettings.address()) +
      (server?.started_here ? ' · ' + t('startedHere') : '') +
      (server?.online ? '' : ' · ' + t('nowOff'))
    );
  });
}
