import { DIALOG_DATA, DialogRef } from '@angular/cdk/dialog';
import { Component, inject, signal } from '@angular/core';
import { FormField, form } from '@angular/forms/signals';
import { LanguagePipe } from '../../../language/language-pipe';
import { Icon } from '../../icon/icon';
import { DialogButtonData } from '../interfaces/dialog-button-data';
import { DialogData } from '../interfaces/dialog-data';

/**
 * The body of every dialog ModalService opens: an optional title, a text, a field to type in, a row of buttons
 * (more than two: one under the other, the main one first). A click closes it with that button's action() result;
 * Enter in the field presses the main button. Esc leaves this dialog only: it goes no further, so the settings or the
 * turn under it stay as they are.
 */
@Component({
  selector: 'mx-service-modal',
  imports: [FormField, Icon, LanguagePipe],
  templateUrl: './service-modal.html',
  styleUrl: './service-modal.scss',
  host: { '(keydown.escape)': 'leave($event)' },
})
export class ServiceModal {
  private readonly dialogRef = inject<DialogRef<unknown>>(DialogRef);
  protected readonly data = inject<DialogData>(DIALOG_DATA);
  protected readonly typed = signal({ value: this.data.input ?? '' });
  protected readonly field = form(this.typed);

  protected press(button: DialogButtonData): void {
    this.dialogRef.close(button.action(this.typed().value));
  }

  protected pressMain(): void {
    const main = this.data.buttons.find((button) => button.kind === 'main');
    if (main) this.press(main);
  }

  protected leave(event?: Event): void {
    event?.stopPropagation();
    this.dialogRef.close(undefined);
  }
}
