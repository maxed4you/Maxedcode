import { Component, computed, input } from '@angular/core';
import { splitCommand } from '../split-command';

@Component({
  imports: [],
  selector: 'mx-settings-group',
  styleUrl: './settings-group.scss',
  templateUrl: './settings-group.html',
})
/** A group of a settings section: its heading (with the terminal command), a hint, and a card of rows (projected). */
export class SettingsGroup {
  /** Texts already in the user's language. */
  readonly title = input('');
  readonly hint = input('');

  /** The title's name, and the terminal command it ends with (shown as a tag). */
  protected readonly parts = computed(() => splitCommand(this.title()));
}
