import { Component, inject, signal } from '@angular/core';
import { LanguagePipe } from '../../../language/language-pipe';
import { Layout } from '../../../layout/layout';
import { Icon } from '../../../shared/icon/icon';
import { Drafts } from '../../composer/drafts';
import { OpenChats } from '../../session/open-chats';

/** Where the button shows and the text it quotes. */
interface Selected {
  text: string;
  top: number;
  left: number;
}

/** Text selected in the chat: a button over it puts it into the input as a quote, to ask about it. */
@Component({
  selector: 'mx-quote-button',
  imports: [Icon, LanguagePipe],
  templateUrl: './quote-button.html',
  styleUrl: './quote-button.scss',
  host: { '(document:mouseup)': 'look($event)' },
})
export class QuoteButton {
  private readonly drafts = inject(Drafts);
  private readonly openChats = inject(OpenChats);
  private readonly layout = inject(Layout);

  protected readonly selected = signal<Selected | null>(null);

  /** After a mouse button is let go: is there text selected in the chat? */
  protected look(event: MouseEvent): void {
    if ((event.target as HTMLElement).closest?.('.quote-btn')) return;
    // the selection is final only after this event
    setTimeout(() => {
      const selection = getSelection();
      const text = selection ? String(selection).trim() : '';
      const inChat = selection?.anchorNode?.parentElement?.closest('mx-chat-log');
      if (!text || !selection?.rangeCount || !inChat) {
        this.selected.set(null);
        return;
      }
      const box = selection.getRangeAt(0).getBoundingClientRect();
      this.selected.set({
        text,
        top: Math.max(8, box.top - 36),
        left: Math.max(8, Math.min(innerWidth - 130, box.left)),
      });
    });
  }

  protected quote(): void {
    const selected = this.selected();
    if (!selected) return;
    const session = this.openChats.current();
    this.drafts.change(session, { quotes: [...this.drafts.of(session)().quotes, selected.text] });
    this.selected.set(null);
    getSelection()?.removeAllRanges();
    this.layout.focusInput();
  }
}
