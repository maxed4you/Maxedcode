import { Component, computed, inject, input, signal } from '@angular/core';
import { LanguagePipe } from '../../../language/language-pipe';
import { prettyArgs, resultDiff } from '../../answer/step-info';
import { MarkdownView } from '../../markdown/markdown-view/markdown-view';
import { ChatSession } from '../../session/chat-session';
import { Language } from '../../../language/language';
import { traceTurns } from './trace-turns';

/**
 * The trace view: every message of the chat as the model saw it — what was sent, the model's reasoning, text and
 * calls with their arguments, each tool's result — by turns, with a search over all of it.
 */
@Component({
  selector: 'mx-trace-view',
  imports: [LanguagePipe, MarkdownView],
  templateUrl: './trace-view.html',
  styleUrl: './trace-view.scss',
})
export class TraceView {
  private readonly language = inject(Language);

  readonly session = input.required<ChatSession>();

  protected readonly search = signal('');
  /** Turns folded by a click on their head. */
  protected readonly closed = signal(new Set<number>());
  protected readonly allOpen = signal(true);
  /** The messages are kept outside signals: the entries change when a turn adds to them. */
  protected readonly turns = computed(() => {
    this.session().entries();
    return traceTurns(this.session().items, this.search());
  });
  protected readonly found = computed(() =>
    this.search().trim() ? this.turns().reduce((count, turn) => count + turn.messages.length, 0) : null,
  );
  protected readonly prettyArgs = prettyArgs;
  protected readonly resultDiff = resultDiff;

  protected isOpen(turn: number): boolean {
    return this.allOpen() !== this.closed().has(turn);
  }

  protected toggle(turn: number): void {
    const closed = new Set(this.closed());
    if (closed.has(turn)) closed.delete(turn);
    else closed.add(turn);
    this.closed.set(closed);
  }

  protected toggleAll(): void {
    this.allOpen.update((open) => !open);
    this.closed.set(new Set());
  }

  protected seconds(ms: number): string {
    return `${this.language.text('modelTime')} ${(ms / 1000).toFixed(1)} ${this.language.text('sec')}`;
  }
}
