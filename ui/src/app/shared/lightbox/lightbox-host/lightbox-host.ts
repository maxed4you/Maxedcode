import { Component, ElementRef, computed, effect, inject, signal, viewChild } from '@angular/core';
import { LanguagePipe } from '../../../language/language-pipe';
import { sizeText } from '../../../chat/message/size-text';
import { Language } from '../../../language/language';
import { ServerApi } from '../../../server/server-api';
import { Icon } from '../../icon/icon';
import { Lightbox } from '../lightbox';

const SMALLEST = 0.05;
const LARGEST = 8;

/** Where a drag of a zoomed picture started. */
interface DragStart {
  x: number;
  y: number;
  left: number;
  top: number;
  moved: boolean;
}

/**
 * The lightbox: one picture over the whole window. Fitted into the window at first (never enlarged); a click
 * switches to its own pixels at the clicked point, a drag moves it, the wheel zooms. Arrows walk the pictures,
 * Esc closes.
 */
@Component({
  selector: 'mx-lightbox-host',
  imports: [Icon, LanguagePipe],
  templateUrl: './lightbox-host.html',
  styleUrl: './lightbox-host.scss',
  host: {
    '(document:keydown)': 'onKey($event)',
    '(window:resize)': 'refit()',
  },
})
export class LightboxHost {
  protected readonly lightbox = inject(Lightbox);
  private readonly language = inject(Language);
  private readonly server = inject(ServerApi);

  private readonly stage = viewChild<ElementRef<HTMLElement>>('stage');
  private readonly image = viewChild<ElementRef<HTMLImageElement>>('image');
  private readonly closeButton = viewChild<ElementRef<HTMLButtonElement>>('closeButton');

  /** 0: fitted into the window; otherwise the picture's own pixels times this. */
  protected readonly scale = signal(0);
  /** The picture's own width and height, once it has loaded. */
  private readonly naturalSize = signal<{ width: number; height: number } | null>(null);
  /** The scale that fits the picture into the window (at most 1); counted again when the window changes. */
  private readonly fitScale = signal(1);
  private drag: DragStart | null = null;

  protected readonly shownScale = computed(() => this.scale() || this.fitScale());
  protected readonly width = computed(() => {
    const size = this.naturalSize();
    return size ? Math.round(size.width * this.shownScale()) + 'px' : '';
  });
  protected readonly zoomText = computed(() => (this.naturalSize() ? Math.round(this.shownScale() * 100) + '%' : ''));
  protected readonly info = computed(() => {
    const size = this.naturalSize();
    const picture = this.lightbox.picture();
    const count = this.lightbox.pictures().length;
    return [
      size ? `${size.width} × ${size.height}` : '',
      sizeText(picture?.size, this.language),
      count > 1 ? `${this.lightbox.index() + 1} / ${count}` : '',
    ]
      .filter(Boolean)
      .join(' · ');
  });

  constructor() {
    // a new picture starts fitted; the close button takes the focus so keys reach the lightbox, not the chat
    effect(() => {
      this.lightbox.picture();
      this.scale.set(0);
      this.naturalSize.set(null);
      queueMicrotask(() => this.closeButton()?.nativeElement.focus());
    });
  }

  protected loaded(): void {
    const image = this.image()?.nativeElement;
    if (!image) return;
    this.naturalSize.set({ width: image.naturalWidth, height: image.naturalHeight });
    this.refit();
  }

  protected refit(): void {
    const stage = this.stage()?.nativeElement;
    const size = this.naturalSize();
    if (!stage || !size) return;
    this.fitScale.set(Math.min(1, stage.clientWidth / (size.width || 1), stage.clientHeight / (size.height || 1)));
  }

  protected setScale(scale: number): void {
    this.scale.set(scale && Math.abs(scale - this.fitScale()) < 0.005 ? 0 : scale);
  }

  protected zoomBy(direction: number): void {
    const next = this.shownScale() * (direction > 0 ? 1.25 : 0.8);
    this.setScale(Math.max(SMALLEST, Math.min(LARGEST, next)));
  }

  protected toggleZoom(): void {
    this.setScale(this.scale() ? 0 : 1);
  }

  protected openFolder(): void {
    const path = this.lightbox.picture()?.path;
    if (path) void this.server.post('/api/open', { path: path.replace(/[\\/][^\\/]*$/, '') || '/', app: 'explorer' });
  }

  protected onWheel(event: WheelEvent): void {
    if (!event.ctrlKey && this.scale()) return; // zoomed: the wheel scrolls
    event.preventDefault();
    this.zoomBy(-event.deltaY);
  }

  protected pointerDown(event: PointerEvent): void {
    const stage = this.stage()?.nativeElement;
    if (event.button || !stage) return;
    this.drag = { x: event.clientX, y: event.clientY, left: stage.scrollLeft, top: stage.scrollTop, moved: false };
    (event.target as HTMLElement).setPointerCapture(event.pointerId);
  }

  protected pointerMove(event: PointerEvent): void {
    const stage = this.stage()?.nativeElement;
    if (!this.drag || !stage) return;
    if (Math.abs(event.clientX - this.drag.x) + Math.abs(event.clientY - this.drag.y) > 4) this.drag.moved = true;
    stage.scrollLeft = this.drag.left + this.drag.x - event.clientX;
    stage.scrollTop = this.drag.top + this.drag.y - event.clientY;
  }

  /** A click without a move: fitted ↔ own pixels, keeping the clicked point in view. */
  protected pointerUp(event: PointerEvent): void {
    const drag = this.drag;
    this.drag = null;
    const stage = this.stage()?.nativeElement;
    const image = this.image()?.nativeElement;
    if (!drag || drag.moved || !stage || !image) return;
    const box = image.getBoundingClientRect();
    const across = (event.clientX - box.left) / box.width;
    const down = (event.clientY - box.top) / box.height;
    this.setScale(this.scale() ? 0 : this.fitScale() < 1 ? 1 : 2);
    requestAnimationFrame(() => {
      stage.scrollLeft = across * image.offsetWidth - stage.clientWidth / 2;
      stage.scrollTop = down * image.offsetHeight - stage.clientHeight / 2;
    });
  }

  protected pointerCancel(): void {
    this.drag = null;
  }

  protected backgroundClick(event: MouseEvent): void {
    if (event.target === event.currentTarget || event.target === this.stage()?.nativeElement) this.lightbox.close();
  }

  protected onKey(event: KeyboardEvent): void {
    if (!this.lightbox.isOpen()) return;
    const key = event.key;
    if (key === 'Escape') this.lightbox.close();
    else if (key === 'ArrowLeft' || key === 'ArrowRight') this.lightbox.step(key === 'ArrowLeft' ? -1 : 1);
    else if (key === '+' || key === '=') this.zoomBy(1);
    else if (key === '-') this.zoomBy(-1);
    else if (key === '0') this.setScale(0);
    else return;
    event.preventDefault();
    event.stopPropagation();
  }
}
