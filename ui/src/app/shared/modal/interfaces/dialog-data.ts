import { DialogButtonData } from './dialog-button-data';

/** What ModalService.openModal shows: a title, a text (plain: a new line is a new line), a field, the buttons. */
export interface DialogData {
  title?: string;
  content?: string;
  /** A field to type in, with its first value (a prompt); absent: no field. */
  input?: string;
  buttons: DialogButtonData[];
}
