import { Component, computed, input } from '@angular/core';
import { MarkdownBlocks } from '../markdown-blocks/markdown-blocks';
import { parseMarkdown } from '../markdown';

/** <mx-markdown [text]="answer" />: markdown text, parsed (markdown.ts) and drawn by the templates. */
@Component({
  selector: 'mx-markdown',
  imports: [MarkdownBlocks],
  templateUrl: './markdown-view.html',
  styleUrl: './markdown-view.scss',
})
export class MarkdownView {
  readonly text = input('');

  protected readonly blocks = computed(() => parseMarkdown(this.text()));
}
