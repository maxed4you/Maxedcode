import { Component, input } from '@angular/core';

/** A settings section's title (with the terminal command that does the same, when there is one) and its intro. */
@Component({
  selector: 'mx-section-head',
  templateUrl: './section-head.html',
  styleUrl: './section-head.scss',
})
export class SectionHead {
  /** Texts already in the user's language. */
  readonly title = input.required<string>();
  readonly command = input('');
  readonly intro = input('');
}
