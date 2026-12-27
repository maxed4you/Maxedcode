import { Component, computed, inject, linkedSignal } from '@angular/core';
import { FormField, form } from '@angular/forms/signals';
import { Dialogs } from '../../desktop/dialogs';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { Icon } from '../../shared/icon/icon';
import { Launcher } from '../launcher';
import { RunningRow } from '../running-row/running-row';

/**
 * Adds an own engine: a program, its start script or shortcut, or just its folder is picked; the server says what
 * it is (its models, flags, address are found by themselves); the form filled in from that is saved.
 */
@Component({
  imports: [FormField, Icon, LanguagePipe, RunningRow],
  selector: 'mx-engine-form',
  styleUrl: './engine-form.scss',
  templateUrl: './engine-form.html',
})
export class EngineForm {
  protected readonly launcher = inject(Launcher);
  private readonly language = inject(Language);
  private readonly dialogs = inject(Dialogs);

  protected readonly state = this.launcher.engineForm;
  /** The path typed (pick step) and the engine being edited (edit step), as form fields. */
  protected readonly fields = linkedSignal(() => {
    const state = this.state();
    const engine = state?.engine;
    return {
      path: state?.path ?? '',
      name: engine?.name ?? '',
      command: engine?.command ?? '',
      dirs: (engine?.dirs ?? []).join('; '),
      exts: Array.isArray(engine?.exts) ? engine!.exts.join(', ') : engine?.exts ?? '',
      base: engine?.base ?? '',
    };
  });
  protected readonly fieldsForm = form(this.fields);
  /** The command has {model}: maxedcode puts the model and the context in; else it runs as it is. */
  protected readonly templated = computed(() => /\{model\}/.test(this.fields().command));
  protected readonly running = computed(() => this.launcher.data()?.servers.find((s) => s.kind === 'other')?.running_list ?? []);
  protected readonly hint = computed(() => {
    const state = this.state();
    if (!state?.engine || state.engine.id) return '';
    if (state.known) return this.language.text('engKnown').replace('{x}', state.engine.name).replace('{n}', String(state.models ?? 0));
    return this.templated() ? this.language.text('engGuessed') : this.language.text('engScript');
  });

  protected next(): void {
    void this.launcher.inspect(this.fields().path.trim());
  }

  protected async pickFile(): Promise<void> {
    const [path] = await this.dialogs.pickFiles('');
    if (path) void this.launcher.inspect(path);
  }

  protected async pickFolder(): Promise<void> {
    const folder = await this.dialogs.pickFolder('', this.language.text('engPickDir'));
    if (folder) void this.launcher.inspect(folder);
  }

  protected async addModelFolder(): Promise<void> {
    const folder = await this.dialogs.pickFolder('', this.language.text('ggufDir'));
    if (folder) this.fields.update((f) => ({ ...f, dirs: [f.dirs, folder].filter(Boolean).join('; ') }));
  }

  protected save(): void {
    const fields = this.fields();
    const engine = this.state()?.engine;
    void this.launcher.saveEngine({
      do: 'engine-save',
      ...engine,
      name: fields.name,
      command: fields.command,
      dirs: fields.dirs.split(';').map((dir) => dir.trim()).filter(Boolean),
      exts: fields.exts,
      base: fields.base,
    });
  }

  protected close(): void {
    this.launcher.engineForm.set(null);
  }
}
