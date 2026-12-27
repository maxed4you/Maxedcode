/** A button of a dialog. `action()` runs on click; what it returns is the dialog's result. */
export interface DialogButtonData {
  name: string;
  /** main: the one Enter presses; danger: it deletes or stops something; plain (the default): any other. */
  kind?: 'main' | 'danger' | 'plain';
  /** typed: the text of the dialog's field, when it has one (a prompt). */
  action: (typed: string) => unknown;
}
