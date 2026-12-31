import { Component, inject, output } from '@angular/core';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { Toasts } from '../toast/toasts';

/** Puts what is on the clipboard into the field beside it (a key, an address): nothing to type. */
@Component({
  selector: 'mx-paste-button',
  imports: [LanguagePipe],
  templateUrl: './paste-button.html',
  styleUrl: './paste-button.scss',
})
export class PasteButton {
  private readonly language = inject(Language);
  private readonly toasts = inject(Toasts);

  readonly pasted = output<string>();

  protected async paste(): Promise<void> {
    const text = await navigator.clipboard.readText().catch(() => '');
    if (text.trim()) this.pasted.emit(text.trim());
    else this.toasts.show(this.language.text('pasteEmpty'));
  }
}
