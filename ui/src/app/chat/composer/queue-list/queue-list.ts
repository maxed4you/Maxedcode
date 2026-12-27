import { Component, computed, inject, input } from '@angular/core';
import { Language } from '../../../language/language';
import { LanguagePipe } from '../../../language/language-pipe';
import { Icon } from '../../../shared/icon/icon';
import { Toasts } from '../../../shared/toast/toasts';
import { PICTURE } from '../../message/constants/picture-files';
import { MessageParts } from '../../message/interfaces/message-parts';
import { splitMessage } from '../../message/message-format';
import { ChatSession } from '../../session/chat-session';
import { QueuedMessage } from '../../session/interfaces/queued-message';
import { SteerMessage } from '../../session/interfaces/steer-message';
import { Turns } from '../../session/turns';

/** One row of the list: what it is, the message, and what a click on it or its cross does. */
interface QueueRow {
  labelKey: 'steerWait' | 'queued';
  message: QueuedMessage;
  /** The message was sent into the running turn and is not read yet. */
  steer: SteerMessage | null;
  /** What the row shows: the text, its quotes and files. */
  parts: MessageParts;
}

/**
 * The messages that wait, above the input: those sent into the running turn and not read yet, and those for the
 * turns after it. A click on one puts it back into the input; its cross takes it out.
 */
@Component({
  selector: 'mx-queue-list',
  imports: [Icon, LanguagePipe],
  templateUrl: './queue-list.html',
  styleUrl: './queue-list.scss',
})
export class QueueList {
  private readonly turns = inject(Turns);
  private readonly toasts = inject(Toasts);
  private readonly language = inject(Language);

  readonly session = input.required<ChatSession>();

  protected readonly rows = computed<QueueRow[]>(() => {
    const session = this.session();
    const row = (labelKey: QueueRow['labelKey'], message: QueuedMessage, steer: SteerMessage | null): QueueRow => ({
      labelKey,
      message,
      steer,
      parts: splitMessage(message.shown || message.text),
    });
    return [
      ...session.steers().map((steer) => row('steerWait', steer, steer)),
      ...session.early().map((message) => row('steerWait', message, null)),
      ...session.queue().map((message) => row('queued', message, null)),
    ];
  });

  protected isPicture(name: string): boolean {
    return PICTURE.test(name);
  }

  /** Back into the input (edit) or away. */
  protected async takeOut(row: QueueRow, edit: boolean): Promise<void> {
    if (!row.steer) {
      this.turns.removeQueued(this.session(), row.message, edit);
      return;
    }
    const taken = await this.turns.takeBack(this.session(), row.steer, edit).catch(() => false);
    if (!taken) this.toasts.show(this.language.text('steerRead'));
  }
}
