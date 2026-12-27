import { Component, computed, inject, input } from '@angular/core';
import { DatePipe } from '@angular/common';
import { Language } from '../../../language/language';
import { LanguagePipe } from '../../../language/language-pipe';
import { copyText } from '../../../shared/clipboard';
import { Icon } from '../../../shared/icon/icon';
import { Toasts } from '../../../shared/toast/toasts';
import { AttachmentCard } from '../attachment-card/attachment-card';
import { splitMessage } from '../message-format';
import { QuoteCard } from '../quote-card/quote-card';

/** The user's message on the right: its quotes and files above, the text in a bubble, its time and a copy button. */
@Component({
  selector: 'mx-user-message',
  imports: [AttachmentCard, DatePipe, Icon, LanguagePipe, QuoteCard],
  templateUrl: './user-message.html',
  styleUrl: './user-message.scss',
})
export class UserMessage {
  private readonly language = inject(Language);
  private readonly toasts = inject(Toasts);

  readonly text = input.required<string>();
  /** When it was sent in this window (ms since 1970); none for a message of a saved chat. */
  readonly time = input<number | null>(null);

  protected readonly parts = computed(() => splitMessage(this.text()));

  protected async copy(): Promise<void> {
    if (await copyText(this.parts().text || this.text())) this.toasts.show(this.language.text('copied'));
  }
}
