import { Component, Service, inject, signal } from '@angular/core';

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

/** Draws the toast (one place in the window: the app shell). */
@Component({
  selector: 'mx-toast-host',
  template: `
    @if (toasts.message(); as text) {
      <div class="toast" role="status">{{ text }}</div>
    }
  `,
})
export class ToastHost {
  protected readonly toasts = inject(Toasts);
}
