import { Component, input } from '@angular/core';
import { Theme } from '../../appearance/interfaces/theme';

/** A small drawing of the window in a theme; "system" is half of each. */
@Component({
  selector: 'mx-theme-preview',
  templateUrl: './theme-preview.html',
  styleUrl: './theme-preview.scss',
})
export class ThemePreview {
  readonly theme = input.required<Theme>();
}
