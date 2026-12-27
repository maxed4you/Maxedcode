import { ModalChoice } from './modal-choice';

/** What a dialog asks: its title, its text, a field to type in (a prompt), its buttons. */
export interface ModalRequest {
  title: string;
  text?: string;
  /** A field to type in, with its first value (a prompt); absent: no field. */
  input?: string;
  choices: ModalChoice[];
  /** The answer of Esc, a click outside and the cross ('' when the dialog cannot be left that way). */
  cancel: string;
}
