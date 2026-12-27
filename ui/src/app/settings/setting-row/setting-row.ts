import { Component, input } from '@angular/core';

/**
 * One row of a settings section: its name (with a hint on hover, or a line under it) on the left, its control
 * on the right; a wide row puts the control under the name.
 */
@Component({
  selector: 'mx-setting-row',
  templateUrl: './setting-row.html',
  styleUrl: './setting-row.scss',
  host: { '[class.wide]': 'wide()' },
})
export class SettingRow {
  /** Texts already in the user's language. */
  readonly label = input.required<string>();
  readonly sub = input('');
  /** A longer explanation, shown when the mouse rests on the name. */
  readonly hint = input('');
  readonly wide = input(false);
}
