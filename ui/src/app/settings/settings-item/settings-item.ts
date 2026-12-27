import { Component, input, output } from '@angular/core';

/**
 * One row of a settings list: a name, a line about it, and its buttons (projected). A row with a file opens it
 * when clicked.
 */
@Component({
  imports: [],
  selector: 'mx-settings-item',
  styleUrl: './settings-item.scss',
  templateUrl: './settings-item.html',
})
export class SettingsItem {
  /** Texts already in the user's language. */
  readonly name = input.required<string>();
  readonly sub = input('');
  readonly title = input('');
  /** The row is a link: a click opens what it names. */
  readonly link = input(false);
  /** The list is empty: the row says "none" in a quieter colour. */
  readonly empty = input(false);
  readonly opened = output<void>();

  /** A click or Enter on the row (not on its own buttons) opens what it names. */
  protected open(event: Event): void {
    if (this.link() && !(event.target as HTMLElement).closest('.set-item-act')) this.opened.emit();
  }
}
