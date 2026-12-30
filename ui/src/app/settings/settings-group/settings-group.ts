import { Component, computed, input } from '@angular/core';
import { FoundHere } from '../found-here';
import { splitCommand } from '../split-command';

/** A group of a settings section: its heading (with the terminal command), a hint, and a card of rows (projected). */
@Component({
  hostDirectives: [{ directive: FoundHere, inputs: ['mxFoundHere: title'] }],
  selector: 'mx-settings-group',
  styleUrl: './settings-group.scss',
  templateUrl: './settings-group.html',
})
export class SettingsGroup {
  /** Texts already in the user's language. */
  readonly title = input('');
  readonly hint = input('');

  /** The title's name, and the terminal command it ends with (shown as a tag). */
  protected readonly parts = computed(() => splitCommand(this.title()));
}
