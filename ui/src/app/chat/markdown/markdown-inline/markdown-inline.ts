import { Component, inject, input } from '@angular/core';
import { Panel } from '../../../panel/panel';
import { LOCAL_PAGE } from '../../../panel/constants/local-page';
import { Inline } from '../interfaces/markdown-tree';

/** The pieces of one markdown line: text, marks, code, links and paths (a click on a path opens it; a page of this
 * computer, such as the agent's dev server, opens in the panel's browser). */
@Component({
  selector: 'mx-markdown-inline',
  imports: [MarkdownInline],
  templateUrl: './markdown-inline.html',
  styleUrl: './markdown-inline.scss',
})
export class MarkdownInline {
  protected readonly panel = inject(Panel);

  readonly content = input.required<Inline[]>();

  protected openLink(event: MouseEvent, url: string): void {
    if (event.ctrlKey || event.metaKey || !LOCAL_PAGE.test(url)) return; // the system's browser
    event.preventDefault();
    this.panel.openBrowser(url);
  }
}
