import { Component, computed, inject, input, output } from '@angular/core';
import { contextLabel, shortAddress } from '../../agent-settings/model-names';
import { FoundServer } from '../../agent-settings/interfaces/found-server';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';

/**
 * A model server in a list: a light, its name and models, and Connect (or "connected"). One that is installed but
 * does not run only says so; its address can be put into the address field.
 */
@Component({
  imports: [LanguagePipe],
  selector: 'mx-server-row',
  styleUrl: './server-row.scss',
  templateUrl: './server-row.html',
})
export class ServerRow {
  private readonly language = inject(Language);

  readonly server = input.required<FoundServer>();
  /** The agent uses this server now. */
  readonly current = input(false);
  readonly connect = output<void>();
  /** Put its address into the address field. */
  readonly fill = output<string>();

  protected readonly shortAddress = shortAddress;
  protected readonly name = computed(() => {
    const server = this.server();
    const label = server.label === 'OpenAI-compatible server' ? this.language.text('ownServer') : server.label;
    return label + (server.host ? ' · ' + server.host : '');
  });
  protected readonly about = computed(() => {
    const server = this.server();
    if (!server.running) return this.language.text('notRunning') + (server.path ? ' · ' + server.path : '');
    const models = server.models ?? [];
    const model = server.loaded || (models.length === 1 ? models[0] : models.length ? models.length + ' ' + this.language.text('setupModels') : '');
    return [model, server.ctx ? contextLabel(server.ctx) : '', shortAddress(server.base)].filter(Boolean).join(' · ');
  });
}
