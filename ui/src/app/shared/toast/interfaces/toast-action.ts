/** A button on a toast: its text (already in the user's language) and what it does. */
export interface ToastAction {
  label: string;
  run: () => void;
}
