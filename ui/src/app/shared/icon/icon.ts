import { Component, computed, inject, input } from '@angular/core';
import { DomSanitizer } from '@angular/platform-browser';
import { FOLDER_COLOR, ICONS } from './icons';

/**
 * <mx-icon name="search" /> or <mx-icon name="folder" size="s14" />: one of the window's icons (icons.ts).
 * The icon itself is a fixed SVG of this app, so it may be put into the page as it is.
 */
@Component({
  selector: 'mx-icon',
  template: `<span class="icon" [innerHTML]="svg()"></span>`,
  host: { style: 'display: contents' },
})
export class Icon {
  private readonly sanitizer = inject(DomSanitizer);

  /** The icon's name in icons.ts, or "folderColor". */
  readonly name = input.required<string>();
  /** An extra class for its size, such as "s14". */
  readonly size = input('');

  protected readonly svg = computed(() => {
    const name = this.name();
    const html =
      name === 'folderColor'
        ? FOLDER_COLOR
        : `<svg class="i ${this.size()}" viewBox="0 0 24 24">${ICONS[name] ?? ''}</svg>`;
    return this.sanitizer.bypassSecurityTrustHtml(html);
  });
}
