import { Component, input } from '@angular/core';
import { Badge } from '../../shared/badge/badge';
import { Icon } from '../../shared/icon/icon';

/** maxedcode and what it works with (the model server, the browser), a line between them: whole when they are connected. */
@Component({
  imports: [Badge, Icon],
  selector: 'mx-link-line',
  styleUrl: './link-line.scss',
  templateUrl: './link-line.html',
  host: { '[class.on]': 'on()' },
})
export class LinkLine {
  readonly on = input(false);
  readonly icon = input.required<string>();
  /** Texts already in the user's language. */
  readonly name = input.required<string>();
  readonly sub = input('');
}
