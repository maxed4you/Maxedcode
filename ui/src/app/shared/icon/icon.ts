import { Component, input } from '@angular/core';

/** <mx-icon name="search" /> or <mx-icon name="folder" size="s14" />: one of the window's icons (icon.html). */
@Component({
  selector: 'mx-icon',
  templateUrl: './icon.html',
  styleUrl: './icon.scss',
})
export class Icon {
  /** The icon's name: one of the @case names in icon.html. */
  readonly name = input.required<string>();
  /** A class for its size, such as "s14". */
  readonly size = input('');
}
