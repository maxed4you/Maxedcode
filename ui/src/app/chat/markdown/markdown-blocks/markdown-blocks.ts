import { NgTemplateOutlet } from '@angular/common';
import { Component, input } from '@angular/core';
import { LanguagePipe } from '../../../language/language-pipe';
import { Icon } from '../../../shared/icon/icon';
import { CodeBlockView } from '../code-block/code-block';
import { Block } from '../interfaces/markdown-tree';
import { MarkdownInline } from '../markdown-inline/markdown-inline';

/** Markdown blocks (headings, paragraphs, lists, quotes, callouts, tables, code), each by its own template. */
@Component({
  selector: 'mx-markdown-blocks',
  imports: [CodeBlockView, Icon, LanguagePipe, MarkdownBlocks, MarkdownInline, NgTemplateOutlet],
  templateUrl: './markdown-blocks.html',
  styleUrl: './markdown-blocks.scss',
})
export class MarkdownBlocks {
  readonly blocks = input.required<Block[]>();
}
