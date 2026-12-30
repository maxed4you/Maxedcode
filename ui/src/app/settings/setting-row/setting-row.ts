import { Component, input } from '@angular/core';
import { FoundHere } from '../found-here';

/**
 * One row of a settings card: its name with a line about it on the left, its control on the right; a wide row puts
 * the control under the name. A row the settings' search leads to comes into view and lights up once.
 */
@Component({
  selector: 'mx-setting-row',
  templateUrl: './setting-row.html',
  styleUrl: './setting-row.scss',
  hostDirectives: [{ directive: FoundHere, inputs: ['mxFoundHere: label'] }],
  host: { '[class.wide]': 'wide()' },
})
export class SettingRow {
  /** Texts already in the user's language. */
  readonly label = input.required<string>();
  readonly sub = input('');
  readonly wide = input(false);
}
