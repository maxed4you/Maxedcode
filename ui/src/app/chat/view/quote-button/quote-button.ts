import { Component, inject, signal } from '@angular/core';
import { LanguagePipe } from '../../../language/language-pipe';
import { Icon } from '../../../shared/icon/icon';
import { ToChat } from '../../composer/to-chat';
import { quoteSource } from './quote-source';

/** Where the button shows, the text it quotes and the file it is from ('' in the chat). */
interface Selected {
  text: string;
  source: string;
  top: number;
  left: number;
}

/** Text selected in the chat or in a file of the side panel: a button over it puts it into the input as a quote, to ask about it. */
@Component({
  selector: 'mx-quote-button',
  imports: [Icon, LanguagePipe],
  templateUrl: './quote-button.html',
  styleUrl: './quote-button.scss',
  host: { '(document:mouseup)': 'look($event)' },
})
export class QuoteButton {
  private readonly toChat = inject(ToChat);

  protected readonly selected = signal<Selected | null>(null);

  /** After a mouse button is let go: is there text selected in the chat, or in a file shown? */
  protected look(event: MouseEvent): void {
    if ((event.target as HTMLElement).closest?.('.quote-btn')) return;
    // the selection is final only after this event
    setTimeout(() => {
      const selection = getSelection();
      const text = selection ? String(selection).trim() : '';
      const inChat = selection?.anchorNode?.parentElement?.closest('mx-chat-log, [data-quote]');
      if (!text || !selection?.rangeCount || !inChat) {
        this.selected.set(null);
        return;
      }
      const box = selection.getRangeAt(0).getBoundingClientRect();
      this.selected.set({
        text,
        source: quoteSource(selection.getRangeAt(0)),
        top: Math.max(8, box.top - 36),
        left: Math.max(8, Math.min(innerWidth - 130, box.left)),
      });
    });
  }

  protected quote(): void {
    const selected = this.selected();
    if (!selected) return;
    this.toChat.quote(selected.text, selected.source);
    this.selected.set(null);
    getSelection()?.removeAllRanges();
  }
}
