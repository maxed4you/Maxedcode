import { Component, inject, input, linkedSignal } from '@angular/core';
import { FormField, form } from '@angular/forms/signals';
import { Dialogs } from '../../desktop/dialogs';
import { LanguagePipe } from '../../language/language-pipe';
import { LaunchServer } from '../interfaces/launch-server';
import { Launcher } from '../launcher';

@Component({
  imports: [FormField, LanguagePipe],
  selector: 'mx-way-form',
  styleUrl: './way-form.scss',
  templateUrl: './way-form.html',
})
/**
 * An own way to start a program: a .bat/.sh/.ps1 or any command line, its name, and the address its server answers
 * at (for "other" a must: nothing else says where it will be).
 */
export class WayForm {
  private readonly launcher = inject(Launcher);
  private readonly dialogs = inject(Dialogs);

  readonly server = input.required<LaunchServer>();

  protected readonly draft = linkedSignal(() => this.launcher.wayDraft() ?? { kind: '', name: '', command: '', base: '' });
  protected readonly draftForm = form(this.draft);

  protected async pickFile(): Promise<void> {
    const command = this.draft().command.replace(/"/g, '');
    const start = command.replace(/[\\/][^\\/]*$/, '');
    const [path] = await this.dialogs.pickFiles(command ? start : '');
    if (!path) return;
    this.draft.update((draft) => ({
      ...draft,
      command: /\s/.test(path) ? `"${path}"` : path,
      name: draft.name || (path.split(/[\\/]/).pop() ?? '').replace(/\.[^.]+$/, ''),
    }));
  }

  protected async save(): Promise<void> {
    const draft = this.draft();
    const server = this.server();
    if (!draft.command.trim() || (server.kind === 'other' && !draft.base.trim())) return;
    const answer = await this.launcher.change({ do: 'way-save', kind: server.kind, id: draft.id ?? null, name: draft.name, command: draft.command, base: draft.base });
    const mine = answer.servers?.find((s) => s.kind === server.kind)?.ways ?? [];
    const added = mine.find((way) => way.source === 'own' && way.command === draft.command.trim());
    this.launcher.wayDraft.set(null);
    if (added) this.launcher.choose(server.kind, { way: added.id });
  }

  protected cancel(): void {
    this.launcher.wayDraft.set(null);
  }
}
