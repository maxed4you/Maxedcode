import { Component, DestroyRef, ElementRef, effect, inject, input, signal, viewChild } from '@angular/core';
import { LanguagePipe } from '../../../language/language-pipe';
import { Icon } from '../../../shared/icon/icon';
import { AnswerView } from '../../answer/answer-view/answer-view';
import { UserMessage } from '../../message/user-message/user-message';
import { ChatSession } from '../../session/chat-session';
import { HelpBox } from '../help-box/help-box';
import { SideQuestion } from '../side-question/side-question';
import { TraceView } from '../trace-view/trace-view';

/** Closer to the end than this (px), the chat counts as read to the end. */
const AT_END = 30;

/**
 * The chat's scrolling area: its messages and answers (or the trace view). It follows a growing answer while the
 * reader is at the end; scrolled up, it stays put and a button brings the reader back to the end.
 */
@Component({
  selector: 'mx-chat-log',
  imports: [AnswerView, HelpBox, Icon, LanguagePipe, SideQuestion, TraceView, UserMessage],
  templateUrl: './chat-log.html',
  styleUrl: './chat-log.scss',
})
export class ChatLog {
  readonly session = input.required<ChatSession>();
  readonly view = input<'chat' | 'trace'>('chat');

  private readonly scroller = viewChild.required<ElementRef<HTMLElement>>('scroller');
  private readonly content = viewChild.required<ElementRef<HTMLElement>>('content');

  /** The chat follows its end (the reader has not scrolled up). */
  private following = true;
  private lastTop = 0;
  protected readonly showToBottom = signal(false);

  constructor() {
    // another chat opened: start at its end
    effect(() => {
      this.session();
      this.following = true;
      requestAnimationFrame(() => this.toEnd());
    });
    // the content grew (a new message, streamed text, a step opened), or the area shrank (a side question's card
    // under it): keep the end in view while following
    effect((onCleanup) => {
      const content = this.content().nativeElement;
      const observer = new ResizeObserver(() => this.stayAtEnd());
      observer.observe(content);
      observer.observe(this.scroller().nativeElement);
      onCleanup(() => observer.disconnect());
    });
    inject(DestroyRef).onDestroy(() => (this.following = false));
  }

  protected onScroll(): void {
    const box = this.scroller().nativeElement;
    if (this.distanceToEnd(box) < AT_END) this.following = true;
    else if (box.scrollTop < this.lastTop - 2) this.following = false; // moved up (not text shrinking at the end)
    this.lastTop = box.scrollTop;
    this.updateButton();
  }

  /** The "to the end" button, and anything that asks the chat to show its end (a message sent). */
  toEnd(): void {
    this.following = true;
    this.stayAtEnd();
  }

  private stayAtEnd(): void {
    const box = this.scroller().nativeElement;
    if (this.following && this.view() === 'chat') {
      box.scrollTop = box.scrollHeight;
      this.lastTop = box.scrollTop;
    }
    this.updateButton();
  }

  private updateButton(): void {
    const box = this.scroller().nativeElement;
    this.showToBottom.set(this.view() === 'chat' && !this.following && this.distanceToEnd(box) >= AT_END);
  }

  private distanceToEnd(box: HTMLElement): number {
    return box.scrollHeight - box.scrollTop - box.clientHeight;
  }
}
