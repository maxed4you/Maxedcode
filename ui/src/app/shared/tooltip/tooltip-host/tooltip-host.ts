import { Component, signal } from '@angular/core';
import { Tooltip } from '../interfaces/tooltip';

const SHOW_AFTER = 450; // ms the pointer rests on an element before its tooltip shows
const MARGIN = 8; // px kept between a tooltip and the window's edges
const HALF_WIDTH = 140; // px: half the widest tooltip, so one near an edge stays in the window

/**
 * The tooltip of every element with a title, drawn by the window instead of the system's plain one. The title moves
 * to data-tip when the pointer or the focus comes (the system tooltip never shows), and becomes the aria-label of an
 * element that has no other name, so a screen reader still reads it.
 */
@Component({
  selector: 'mx-tooltip-host',
  templateUrl: './tooltip-host.html',
  styleUrl: './tooltip-host.scss',
  host: {
    '(document:mouseover)': 'enter($event)',
    '(document:focusin)': 'enter($event)',
    '(document:mouseout)': 'leave($event)',
    '(document:focusout)': 'hide()',
    '(document:mousedown)': 'press()',
    '(document:keydown)': 'hide()',
    '(window:scroll)': 'hide()',
    '(window:blur)': 'hide()',
  },
})
export class TooltipHost {
  protected readonly tip = signal<Tooltip | null>(null);
  private element: HTMLElement | null = null;
  /** Pressed under the pointer: its tooltip stays away until the pointer leaves, or it covers the menu the press opened. */
  private pressed: HTMLElement | null = null;
  private timer: ReturnType<typeof setTimeout> | undefined;

  protected enter(event: Event): void {
    const element = (event.target as Element | null)?.closest?.('[title], [data-tip]') as HTMLElement | null;
    if (!element || element === this.element || element === this.pressed) return;
    this.hide();
    const title = element.getAttribute('title');
    if (title) {
      element.setAttribute('data-tip', title);
      element.removeAttribute('title');
      if (!element.getAttribute('aria-label') && !element.textContent?.trim()) element.setAttribute('aria-label', title);
    }
    const text = element.getAttribute('data-tip');
    if (!text) return;
    this.element = element;
    this.timer = setTimeout(() => this.show(element, text), SHOW_AFTER);
  }

  protected press(): void {
    this.pressed = this.element ?? this.pressed;
    this.hide();
  }

  protected leave(event: MouseEvent): void {
    if (this.pressed && !this.pressed.contains(event.relatedTarget as Node | null)) this.pressed = null;
    if (this.element && !this.element.contains(event.relatedTarget as Node | null)) this.hide();
  }

  protected hide(): void {
    clearTimeout(this.timer);
    this.element = null;
    this.tip.set(null);
  }

  private show(element: HTMLElement, text: string): void {
    if (!element.isConnected) return;
    const box = element.getBoundingClientRect();
    const above = box.bottom + 40 > window.innerHeight;
    const x = Math.min(Math.max(box.left + box.width / 2, MARGIN + HALF_WIDTH), window.innerWidth - MARGIN - HALF_WIDTH);
    this.tip.set({ text, x, y: above ? box.top - 6 : box.bottom + 6, above });
  }
}
