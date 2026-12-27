import { Component, inject } from '@angular/core';
import { LanguagePipe } from '../../../language/language-pipe';
import { AnswerView } from '../../answer/answer-view/answer-view';
import { SideQuestions } from '../side-questions';

/** The side question's answer over the chat: Esc, Enter or a click outside closes it. */
@Component({
  selector: 'mx-side-popup',
  imports: [AnswerView, LanguagePipe],
  templateUrl: './side-popup.html',
  styleUrl: './side-popup.scss',
  host: { '(document:keydown)': 'onKey($event)' },
})
export class SidePopup {
  protected readonly sideQuestions = inject(SideQuestions);

  protected onKey(event: KeyboardEvent): void {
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
