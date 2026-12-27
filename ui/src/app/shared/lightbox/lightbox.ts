import { Service, computed, signal } from '@angular/core';
import { LightboxPicture } from './interfaces/lightbox-picture';

/** The pictures shown over the whole window, one at a time (a click on a picture card opens it). */
@Service()
export class Lightbox {
  readonly pictures = signal<LightboxPicture[]>([]);
  readonly index = signal(0);
  readonly isOpen = computed(() => this.pictures().length > 0);
  readonly picture = computed<LightboxPicture | null>(() => this.pictures()[this.index()] ?? null);

  /** The element that opened it: it gets the focus back when the lightbox closes. */
  private openedFrom: HTMLElement | null = null;

  open(pictures: LightboxPicture[], index: number, from: HTMLElement | null = null): void {
    this.openedFrom = from;
    this.pictures.set(pictures);
    this.index.set(Math.max(0, index));
  }

  /** The next (1) or previous (-1) picture, round the list. */
  step(by: number): void {
    const count = this.pictures().length;
    if (count) this.index.set((this.index() + by + count) % count);
  }

  close(): void {
    this.pictures.set([]);
    if (this.openedFrom?.isConnected) this.openedFrom.focus();
    this.openedFrom = null;
  }
}
