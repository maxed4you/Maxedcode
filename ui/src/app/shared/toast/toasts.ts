import { Service, signal } from '@angular/core';
import { ToastAction } from './interfaces/toast-action';

/** A short message at the bottom of the window that goes by itself ("Copied", "Failed: ..."). */
@Service()
export class Toasts {
  private timer: ReturnType<typeof setTimeout> | undefined;

  /** The message shown now, or null. The text is already in the user's language. */
  readonly message = signal<string | null>(null);
  /** What can be done about it ("Undo"), or null. */
  readonly action = signal<ToastAction | null>(null);

  show(text: string, milliseconds = 1800, action: ToastAction | null = null): void {
    this.message.set(text);
    this.action.set(action);
    clearTimeout(this.timer);
    this.timer = setTimeout(() => this.message.set(null), milliseconds);
  }

  act(): void {
    const action = this.action();
    this.message.set(null);
    action?.run();
  }
}
