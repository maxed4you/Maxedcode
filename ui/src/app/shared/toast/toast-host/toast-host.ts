import { Component, inject } from '@angular/core';
import { Toasts } from '../toasts';

/** Draws the toast (one place in the window: the app shell). */
@Component({
  selector: 'mx-toast-host',
  templateUrl: './toast-host.html',
  styleUrl: './toast-host.scss',
})
export class ToastHost {
  protected readonly toasts = inject(Toasts);
}
