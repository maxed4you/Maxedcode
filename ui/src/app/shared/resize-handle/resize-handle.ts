import { Directive, afterNextRender, inject, input } from '@angular/core';
import { WindowMemory } from '../../window-memory/window-memory';

/**
 * <div class="resize" mxResizeHandle [panel]="side" widthKey="sideW" [smallest]="220" [largest]="420"></div>:
 * dragging this edge changes the panel's width; the width is remembered under `widthKey`. The panel's styles use it as
 * `width: var(--dragged-width, 280px)`, so a rule for a folded or narrow layout can set another width.
 * `fromRight`: the panel is on the right side of the window, so dragging left makes it wider.
 */
@Directive({
  selector: '[mxResizeHandle]',
  host: { '(mousedown)': 'startDrag($event)' },
})
export class ResizeHandle {
  private readonly memory = inject(WindowMemory);

  readonly panel = input.required<HTMLElement>();
  readonly widthKey = input.required<string>();
  readonly smallest = input.required<number>();
  /** The widest it may be, asked at each drag (it may depend on the window's width). */
  readonly largest = input.required<number | (() => number)>();
  readonly fromRight = input(false);

  constructor() {
    afterNextRender(() => {
      const saved = this.memory.get(this.widthKey(), 0);
      if (saved) this.setWidth(saved);
    });
  }

  protected startDrag(event: MouseEvent): void {
    event.preventDefault();
    const startX = event.clientX;
    const startWidth = this.panel().getBoundingClientRect().width;
    const largest = this.largest();
    const widest = typeof largest === 'function' ? largest() : largest;
    document.body.classList.add('resizing');
    const move = (moved: MouseEvent) => {
      const change = this.fromRight() ? startX - moved.clientX : moved.clientX - startX;
      this.setWidth(Math.max(this.smallest(), Math.min(widest, startWidth + change)));
    };
    const stop = () => {
      document.removeEventListener('mousemove', move);
      document.removeEventListener('mouseup', stop);
      document.body.classList.remove('resizing');
      this.memory.set(this.widthKey(), Math.round(this.panel().getBoundingClientRect().width));
    };
    document.addEventListener('mousemove', move);
    document.addEventListener('mouseup', stop);
  }

  private setWidth(width: number): void {
    this.panel().style.setProperty('--dragged-width', width + 'px');
  }
}
