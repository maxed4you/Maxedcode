import { Component, computed, input } from '@angular/core';
import { LanguagePipe } from '../../../language/language-pipe';
import { DiffLine } from '../interfaces/diff-line';

const MOST_LINES = 400;

/** The lines an edit changes: added in green, removed in red, the gaps between parts marked. */
@Component({
  selector: 'mx-diff-view',
  imports: [LanguagePipe],
  templateUrl: './diff-view.html',
  styleUrl: './diff-view.scss',
})
export class DiffView {
  readonly lines = input.required<DiffLine[]>();

  protected readonly shown = computed(() => this.lines().slice(0, MOST_LINES));
  protected readonly hidden = computed(() => Math.max(0, this.lines().length - MOST_LINES));
}
