import { Component, ElementRef, afterNextRender, input, output, viewChild } from '@angular/core';

/**
 * A name typed in place of a row's name (a project, a folder, a chat): Enter or leaving the field saves it, Esc
 * keeps the old one. `saved` comes only with a changed, non-empty name; `closed` comes either way.
 */
@Component({
  selector: 'mx-inline-rename',
  templateUrl: './inline-rename.html',
  styleUrl: './inline-rename.scss',
})
export class InlineRename {
  private readonly field = viewChild.required<ElementRef<HTMLInputElement>>('field');
  private done = false;

  readonly value = input('');
  readonly placeholder = input('');
  readonly saved = output<string>();
  readonly closed = output<void>();

  constructor() {
    afterNextRender(() => {
      this.field().nativeElement.focus();
      this.field().nativeElement.select();
    });
  }

  protected finish(save: boolean): void {
    if (this.done) return;
    this.done = true;
    const name = this.field().nativeElement.value.trim();
    if (save && name && name !== this.value()) this.saved.emit(name);
    this.closed.emit();
  }
}
