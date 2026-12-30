import { Directive, ElementRef, afterRenderEffect, computed, inject, input } from '@angular/core';
import { Layout } from '../layout/layout';
import { splitCommand } from './split-command';

/** On a part of the settings with a name: when the search leads to that name, it comes into view, marked `found`. */
@Directive({
  selector: '[mxFoundHere]',
  host: { '[class.found]': 'found()' },
})
export class FoundHere {
  private readonly layout = inject(Layout);
  private readonly element = inject<ElementRef<HTMLElement>>(ElementRef);

  /** The part's name, already in the user's language. */
  readonly mxFoundHere = input('');

  protected readonly found = computed(() => !!this.mxFoundHere() && this.layout.settingsRow() === splitCommand(this.mxFoundHere()).name);

  constructor() {
    afterRenderEffect(() => {
      if (this.found()) this.element.nativeElement.scrollIntoView?.({ block: 'center' });
    });
  }
}
