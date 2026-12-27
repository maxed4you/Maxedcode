import { Component, inject, input, signal } from '@angular/core';
import { LanguagePipe } from '../../../language/language-pipe';
import { Panel } from '../../../panel/panel';
import { copyText } from '../../../shared/clipboard';
import { Icon } from '../../../shared/icon/icon';
import { CodeBlock } from '../interfaces/markdown-tree';

const COPIED_FOR = 1200;

/** A code block: its language, its highlighted code, and buttons to wrap its lines, copy it, or run it in a terminal. */
@Component({
  selector: 'mx-code-block',
  imports: [Icon, LanguagePipe],
  templateUrl: './code-block.html',
  styleUrl: './code-block.scss',
})
export class CodeBlockView {
  private readonly panel = inject(Panel);

  readonly block = input.required<CodeBlock>();

  protected readonly wrapped = signal(false);
  protected readonly copied = signal(false);

  protected async copyCode(): Promise<void> {
    if (!(await copyText(this.block().code))) return;
    this.copied.set(true);
    setTimeout(() => this.copied.set(false), COPIED_FOR);
  }

  protected runInTerminal(): void {
    this.panel.runInTerminal(this.block().code.trim());
  }
}
