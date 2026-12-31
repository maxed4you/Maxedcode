import { Service, inject } from '@angular/core';
import { Language } from '../../language/language';
import { Layout } from '../../layout/layout';
import { Toasts } from '../../shared/toast/toasts';
import { fileName } from '../message/message-format';
import { mention } from '../message/mention';
import { OpenChats } from '../session/open-chats';
import { Drafts } from './drafts';
import { Uploads } from './uploads';

/** The longest text one quote takes: a whole log would push the chat's own context out. */
const LONGEST_QUOTE = 20_000;

/**
 * What the side panel gives to the open chat: a file or folder, a piece of text with where it is from, a picture. It
 * lands in the input, as if attached or quoted there by hand: nothing is sent until the user sends the message.
 */
@Service()
export class ToChat {
  private readonly openChats = inject(OpenChats);
  private readonly drafts = inject(Drafts);
  private readonly uploads = inject(Uploads);
  private readonly layout = inject(Layout);
  private readonly toasts = inject(Toasts);
  private readonly language = inject(Language);

  /** A file becomes a card over the input, a folder a mention in the text. */
  path(path: string, isFolder = false): void {
    if (isFolder) this.text(mention(path));
    else {
      this.drafts.addFiles(this.openChats.current(), [{ path, name: fileName(path) }]);
      this.done();
    }
  }

  /** Text after what is typed already. */
  text(text: string): void {
    const session = this.openChats.current();
    const typed = this.drafts.of(session)().text;
    this.drafts.change(session, { text: (typed && !/\s$/.test(typed) ? typed + ' ' : typed) + text });
    this.done();
  }

  /** A quote card: `source` (a file and its lines, a terminal, a page) is its first line. */
  quote(text: string, source = ''): void {
    const body = text.replace(/\r\n/g, '\n').replace(/^\n+|\s+$/g, '');
    if (!body) return;
    // the end is kept: a log says what went wrong there
    const kept = body.length > LONGEST_QUOTE ? '…' + body.slice(-LONGEST_QUOTE) : body;
    const session = this.openChats.current();
    this.drafts.change(session, { quotes: [...this.drafts.of(session)().quotes, source ? source + '\n' + kept : kept] });
    this.done();
  }

  picture(picture: File): void {
    this.uploads.start(this.openChats.current(), [picture]);
    this.done();
  }

  private done(): void {
    this.toasts.show(this.language.text('toChatDone'));
    this.layout.focusInput();
  }
}
