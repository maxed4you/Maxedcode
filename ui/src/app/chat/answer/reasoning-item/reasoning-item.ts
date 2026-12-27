import { Component, ElementRef, effect, input, signal, viewChild } from '@angular/core';
import { LanguagePipe } from '../../../language/language-pipe';
import { Icon } from '../../../shared/icon/icon';

/** The model's reasoning in an answer's work list: a click folds it; while it grows it keeps showing its end. */
@Component({
  selector: 'mx-reasoning-item',
  imports: [Icon, LanguagePipe],
  templateUrl: './reasoning-item.html',
  styleUrl: './reasoning-item.scss',
})
export class ReasoningItem {
  private readonly box = viewChild<ElementRef<HTMLElement>>('box');

  readonly text = input('');
  /** Settings -> Chat, "details": terse answers show the reasoning's head only. */
  readonly terse = input(false);

  protected readonly folded = signal(false);

  constructor() {
    // a box the reader has not scrolled up keeps showing its newest lines
    effect(() => {
      this.text();
      const box = this.box()?.nativeElement;
      if (!box) return;
      const atEnd = box.scrollHeight - box.scrollTop - box.clientHeight < 24;
      if (atEnd) requestAnimationFrame(() => (box.scrollTop = box.scrollHeight));
    });
  }
}
