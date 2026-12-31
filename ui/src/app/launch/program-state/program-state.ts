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
  protected readonly light = computed(() => {
    const server = this.server();
    if (server.running) return 'ok';
    return server.kind === 'other' ? '' : server.installed ? 'off' : 'none';
  });
  /** What runs (the model and its context), or that nothing does. */
  protected readonly name = computed(() => {
    const server = this.server();
    const t = (key: string) => this.language.text(key);
    if (!server.running) return t(server.kind === 'other' ? 'about_other' : server.installed ? 'runOff' : 'runNotInstalled');
    const loaded = server.loaded ?? {};
    const model = loaded.model ? shortModelName(loaded.model) : server.kind === 'other' ? '' : t('runNoLoaded');
    const parts = [loaded.label ?? '', model, loaded.model && loaded.ctx ? contextLabel(loaded.ctx) : ''];
    return parts.filter(Boolean).join(' · ') || t('ownServer');
  });
  /** A server started by hand whose start can be read from its process: one of a known engine, or of no program here. */
  protected readonly canRemember = computed(() => {
    const server = this.server();
    return server.running && !server.by_app && (server.kind === 'other' || !!server.engine?.recipe);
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
