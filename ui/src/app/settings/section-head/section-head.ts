import { Component, computed, input } from '@angular/core';
import { Icon } from '../../shared/icon/icon';
import { splitCommand } from '../split-command';

/** The head of a settings section: its icon, its title (with the terminal command that does the same) and its intro. */
@Component({
  imports: [Icon],
  selector: 'mx-section-head',
  templateUrl: './section-head.html',
  styleUrl: './section-head.scss',
})
export class SectionHead {
  readonly icon = input.required<string>();
  /** Texts already in the user's language. */
  readonly title = input.required<string>();
  readonly intro = input('');

  /** The title's name, and the terminal command it ends with (shown as a tag). */
  protected readonly parts = computed(() => splitCommand(this.title()));
}
