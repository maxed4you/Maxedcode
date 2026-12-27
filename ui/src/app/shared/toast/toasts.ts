import { Service, signal } from '@angular/core';

/** A short message at the bottom of the window that goes by itself ("Copied", "Failed: ..."). */
@Service()
export class Toasts {
  private timer: ReturnType<typeof setTimeout> | undefined;

  /** The message shown now, or null. The text is already in the user's language. */
  readonly message = signal<string | null>(null);

  show(text: string, milliseconds = 1800): void {
    this.message.set(text);
    clearTimeout(this.timer);
    this.timer = setTimeout(() => this.message.set(null), milliseconds);
  }
}
