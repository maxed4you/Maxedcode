import { DOCUMENT } from '@angular/common';
import { Component, DestroyRef, ElementRef, effect, inject, signal, untracked, viewChild } from '@angular/core';
import { FormField, form } from '@angular/forms/signals';
import { LanguagePipe } from '../../../language/language-pipe';
import { Icon } from '../../icon/icon';
import { Modals } from '../modals';

/** The dialog over the window that Modals asks: Enter picks the main button, Esc and a click outside leave it. */
@Component({
  selector: 'mx-modal-host',
  imports: [FormField, Icon, LanguagePipe],
  templateUrl: './modal-host.html',
  styleUrl: './modal-host.scss',
})
export class ModalHost {
  protected readonly modals = inject(Modals);
  protected readonly typed = signal({ value: '' });
  protected readonly field = form(this.typed);
  private readonly first = viewChild<ElementRef<HTMLElement>>('first');

  constructor() {
    // Esc is heard first (capture), so it leaves this dialog only: the settings, a menu or the turn under it stay
    const document = inject(DOCUMENT);
    const onKey = (event: KeyboardEvent) => {
      if (event.key !== 'Escape' || !this.modals.current()) return;
      event.stopPropagation();
      this.leave();
    };
    document.addEventListener('keydown', onKey, true);
    inject(DestroyRef).onDestroy(() => document.removeEventListener('keydown', onKey, true));
    // a new dialog: its field's first value, and the focus on the field (else on the main button)
    effect(() => {
      const open = this.modals.current();
      untracked(() => this.typed.set({ value: open?.request.input ?? '' }));
    });
    effect(() => {
      const element = this.first()?.nativeElement;
      if (element) setTimeout(() => element.focus());
    });
  }

  protected pick(id: string): void {
    this.modals.answer(id, this.typed().value);
  }

  protected pickMain(): void {
    const main = this.modals.current()?.request.choices.find((choice) => choice.primary);
    if (main) this.pick(main.id);
  }

  protected leave(): void {
    const open = this.modals.current();
    if (open?.request.cancel) this.pick(open.request.cancel);
  }
}
