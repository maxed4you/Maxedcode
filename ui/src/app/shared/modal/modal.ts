import { Dialog } from '@angular/cdk/dialog';
import { Service, inject } from '@angular/core';
import { Language } from '../../language/language';
import { DialogData } from './interfaces/dialog-data';
import { ServiceModal } from './service-modal/service-modal';

/**
 * Every question the window asks: a dialog of its own over the window (the CDK Dialog, one generic body:
 * ServiceModal), never the browser's confirm() or prompt(). The result is what the clicked button's action()
 * returns; undefined when the dialog is left (Esc, a click outside, the cross).
 *
 * @example
 * const ok = await this.modal.confirm({ content: 'Delete this chat?', confirmLabel: 'Delete', danger: true });
 */
@Service()
export class ModalService {
  private readonly dialog = inject(Dialog);
  private readonly language = inject(Language);

  openModal<R = unknown>(data: DialogData): Promise<R | undefined> {
    const ref = this.dialog.open<R>(ServiceModal, { data, panelClass: 'modal-panel', backdropClass: 'modal-backdrop' });
    return new Promise((resolve) => ref.closed.subscribe(resolve));
  }

  /**
   * The window's one "are you sure": everything that deletes or stops goes through it, so a confirmation reads the
   * same wherever it is met. Leaving the dialog answers false.
   */
  async confirm(ask: { title?: string; content: string; confirmLabel?: string; danger?: boolean }): Promise<boolean> {
    const answer = await this.openModal<boolean>({
      title: ask.title,
      content: ask.content,
      buttons: [
        { name: this.language.text('cancel'), action: () => false },
        { name: ask.confirmLabel ?? this.language.text('modal.ok'), kind: ask.danger ? 'danger' : 'main', action: () => true },
      ],
    });
    return answer === true;
  }

  /** A line to type: its text, or null when the dialog was left. */
  async prompt(ask: { title: string; value?: string; confirmLabel?: string }): Promise<string | null> {
    const answer = await this.openModal<string | null>({
      title: ask.title,
      input: ask.value ?? '',
      buttons: [
        { name: this.language.text('cancel'), action: () => null },
        { name: ask.confirmLabel ?? this.language.text('modal.ok'), kind: 'main', action: (typed) => typed },
      ],
    });
    return answer ?? null;
  }
}
