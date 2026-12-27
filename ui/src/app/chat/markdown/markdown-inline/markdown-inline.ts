import { Component, inject, input } from '@angular/core';
import { Panel } from '../../../panel/panel';
import { Inline } from '../interfaces/markdown-tree';

/** The pieces of one markdown line: text, marks, code, links and paths (a click on a path opens it). */
@Component({
  selector: 'mx-markdown-inline',
  imports: [MarkdownInline],
  templateUrl: './markdown-inline.html',
  styleUrl: './markdown-inline.scss',
})
export class MarkdownInline {
  protected readonly panel = inject(Panel);

  readonly content = input.required<Inline[]>();
}
