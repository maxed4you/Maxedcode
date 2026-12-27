import { Component, computed, input } from '@angular/core';
import { splitCommand } from '../split-command';

/** A settings section's title (with the terminal command that does the same, when there is one) and its intro. */
@Component({
  selector: 'mx-section-head',
  templateUrl: './section-head.html',
  styleUrl: './section-head.scss',
})
export class SectionHead {
  /** Texts already in the user's language. */
  readonly title = input.required<string>();
  readonly intro = input('');

  /** The title's name, and the terminal command it ends with (shown as a tag). */
  protected readonly parts = computed(() => splitCommand(this.title()));
}
