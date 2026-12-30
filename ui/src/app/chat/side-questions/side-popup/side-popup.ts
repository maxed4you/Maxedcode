import { Component, DOCUMENT, DestroyRef, inject } from '@angular/core';
import { LanguagePipe } from '../../../language/language-pipe';
import { AnswerView } from '../../answer/answer-view/answer-view';
import { SideQuestions } from '../side-questions';

/** The side question's answer over the chat: Esc, Enter or a click outside closes it. */
@Component({
  selector: 'mx-side-popup',
  imports: [AnswerView, LanguagePipe],
  templateUrl: './side-popup.html',
  styleUrl: './side-popup.scss',
})
export class SidePopup {
  protected readonly sideQuestions = inject(SideQuestions);

  /**
   * Keys are heard on their way down to the input, before it: the Enter that sends the question finds no popup yet
   * (heard after the input, it closed the popup it had just opened), and the Enter that closes it stays here (the
   * input would stop the running turn with it).
   */
  constructor() {
    const document = inject(DOCUMENT);
    const onKey = (event: KeyboardEvent) => this.onKey(event);
    document.addEventListener('keydown', onKey, { capture: true });
    inject(DestroyRef).onDestroy(() => document.removeEventListener('keydown', onKey, { capture: true }));
  }

  private onKey(event: KeyboardEvent): void {
    if (!this.sideQuestions.popup()) return;
    const closes = event.key === 'Escape' || (event.key === 'Enter' && !event.shiftKey && !event.ctrlKey && !event.isComposing);
    if (!closes) return;
    event.preventDefault();
    event.stopPropagation();
    this.sideQuestions.close();
  }

  protected clickOutside(event: MouseEvent): void {
    if (event.target === event.currentTarget) this.sideQuestions.close();
  }
}
