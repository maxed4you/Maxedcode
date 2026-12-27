import { Component, inject, input, signal } from '@angular/core';
import { LanguagePipe } from '../../../language/language-pipe';
import { Icon } from '../../../shared/icon/icon';
import { WindowMemory } from '../../../window-memory/window-memory';
import { HelperLog } from '../helper-log';

/**
 * A helper's timeline (a subagent or the browser helper) under its step: each step with what it did and its
 * reasoning, folded to a few lines until clicked. Open while the helper works (unless the user folded it before).
 */
@Component({
  selector: 'mx-helper-log-view',
  imports: [Icon, LanguagePipe],
  templateUrl: './helper-log-view.html',
  styleUrl: './helper-log-view.scss',
})
export class HelperLogView {
  private readonly memory = inject(WindowMemory);

  readonly log = input.required<HelperLog>();
  /** The helper still works: its latest step is live. */
  readonly working = input(false);

  protected readonly open = signal(this.memory.get('helperOpen', true));

  protected toggle(): void {
    this.open.update((open) => !open);
    this.memory.set('helperOpen', this.open());
  }
}
