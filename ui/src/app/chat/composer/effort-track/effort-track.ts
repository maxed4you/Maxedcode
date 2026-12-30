import { Component, ElementRef, OnDestroy, afterNextRender, computed, input, model, viewChild } from '@angular/core';
import { LanguagePipe } from '../../../language/language-pipe';
import { drawEffort, stopAt } from './draw-effort';

const TWINKLE_EVERY = 90; // ms: the dots change slowly, the thumb moves at every frame

/**
 * The effort level as a track of twinkling dots to slide along: more dots the harder the model thinks. A small bar
 * marks the usual level. A range field lies over it, so the arrow keys and screen readers work as with any slider.
 */
@Component({
  selector: 'mx-effort-track',
  imports: [LanguagePipe],
  templateUrl: './effort-track.html',
  styleUrl: './effort-track.scss',
})
export class EffortTrack implements OnDestroy {
  private readonly slider = viewChild.required<ElementRef<HTMLInputElement>>('slider');
  private readonly canvas = viewChild.required<ElementRef<HTMLCanvasElement>>('canvas');
  private readonly thumb = viewChild.required<ElementRef<HTMLElement>>('thumb');

  /** The levels the model has, from the quickest to the hardest. */
  readonly levels = input.required<string[]>();
  readonly level = model.required<string>();
  /** The level marked as the usual one. */
  readonly usual = input('');
  /** What it sets, for screen readers (already in the user's language). */
  readonly label = input('');

  protected readonly position = computed(() => Math.max(0, this.levels().indexOf(this.level())));
  private readonly calm = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
  private frame = 0;
  private at: number | null = null;
  private drawnAt = 0;

  constructor() {
    afterNextRender(() => (this.frame = requestAnimationFrame((time) => this.draw(time))));
  }

  ngOnDestroy(): void {
    cancelAnimationFrame(this.frame);
  }

  focus(): void {
    this.slider().nativeElement.focus();
  }

  protected moved(position: string): void {
    this.level.set(this.levels()[+position]);
  }

  private draw(time: number): void {
    this.frame = requestAnimationFrame((next) => this.draw(next));
    const element = this.canvas().nativeElement;
    const { clientWidth: width, clientHeight: height } = element;
    if (!width) return;
    const goal = stopAt(this.position(), this.levels().length, width);
    const moving = this.at === null || Math.abs(goal - this.at) > 0.3;
    if (!moving && time - this.drawnAt < (this.calm ? 500 : TWINKLE_EVERY)) return;
    this.drawnAt = time;
    this.at = this.at === null || this.calm || !moving ? goal : this.at + (goal - this.at) * 0.28;

    const scale = window.devicePixelRatio || 1;
    if (element.width !== Math.round(width * scale) || element.height !== Math.round(height * scale)) {
      element.width = Math.round(width * scale);
      element.height = Math.round(height * scale);
    }
    const canvas = element.getContext('2d');
    if (!canvas) return;
    canvas.setTransform(scale, 0, 0, scale, 0, 0);
    const colour = getComputedStyle(element).getPropertyValue('--dots');
    const usual = this.levels().indexOf(this.usual());
    drawEffort(canvas, { width, height, thumb: this.at, levels: this.levels().length, usual, colour, time: this.calm ? 0 : time });
    this.thumb().nativeElement.style.transform = `translateX(${this.at - 8}px)`;
  }
}
