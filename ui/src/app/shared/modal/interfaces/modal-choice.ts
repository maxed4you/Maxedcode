/** A button of a dialog: what it answers (id) and what it says. */
export interface ModalChoice {
  id: string;
  label: string;
  /** The button Enter presses. */
  primary?: boolean;
  /** It deletes or stops something. */
  danger?: boolean;
}
