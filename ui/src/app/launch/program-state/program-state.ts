import { Component, computed, inject, input } from '@angular/core';
import { contextLabel, shortModelName } from '../../agent-settings/model-names';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { Icon } from '../../shared/icon/icon';
import { LaunchServer } from '../interfaces/launch-server';
import { Launcher } from '../launcher';
import { ModalService } from '../../shared/modal/modal';

/**
 * The state of the program shown: runs (what is loaded), off, not installed; whether maxedcode or the user started
 * it; and its buttons: work with it, stop it, remember how it was started, edit or remove an own engine.
 */
@Component({
  imports: [Icon, LanguagePipe],
  selector: 'mx-program-state',
  styleUrl: './program-state.scss',
  templateUrl: './program-state.html',
})
export class ProgramState {
  protected readonly launcher = inject(Launcher);
  private readonly language = inject(Language);
  private readonly modal = inject(ModalService);

  readonly server = input.required<LaunchServer>();

  protected readonly current = computed(() => this.launcher.isCurrent(this.server()));
  protected readonly line = computed(() => {
    const server = this.server();
    const t = (key: string) => this.language.text(key);
    const loaded = server.loaded ?? {};
    if (server.running) {
      const model = loaded.model ? ' · ' + shortModelName(loaded.model) + (loaded.ctx ? ' · ' + contextLabel(loaded.ctx) : '') : '';
      return t('runRunning') + (loaded.label ? ' · ' + loaded.label : '') + (model || (server.kind === 'other' ? '' : ' · ' + t('runNoLoaded')));
    }
    if (server.kind === 'other') return t('about_other');
    return t(server.installed ? 'runOff' : 'runNotInstalled');
  });

  protected async removeEngine(): Promise<void> {
    const server = this.server();
    const ok = await this.modal.confirm({ content: this.language.text('engRemoveAsk', { x: server.label }), confirmLabel: this.language.text('remove'), danger: true });
    if (ok) await this.launcher.change({ do: 'engine-remove', id: server.kind }).then(() => this.launcher.shownKind.set(''));
  }

  protected editEngine(): void {
    this.launcher.engineForm.set({ step: 'edit', engine: { ...this.server().engine! } });
  }
}
