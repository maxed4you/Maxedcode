import { Service, inject } from '@angular/core';
import { Desktop } from '../desktop/desktop';

const LONGEST_TITLE = 80;

/**
 * Tells the user something happened while they look elsewhere (a turn finished, a step waits for a yes): the desktop
 * window shows a system notification and flashes its taskbar button; a plain browser tab shows its own notification.
 * Nothing when the window is in front and shows that chat.
 */
@Service()
export class Notifier {
  private readonly desktop = inject(Desktop);

  notify(title: string, text: string, shownNow: boolean): void {
    if (document.hasFocus() && shownNow) return;
    const heading = (title || 'maxedcode').slice(0, LONGEST_TITLE);
    if (this.desktop.available) {
      this.desktop.notify(heading, text);
    } else if (typeof Notification !== 'undefined') {
      if (Notification.permission === 'granted') new Notification(heading, { body: text });
      else if (Notification.permission === 'default') void Notification.requestPermission();
    }
  }
}
