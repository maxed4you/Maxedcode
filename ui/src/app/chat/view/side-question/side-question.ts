import { Component, input } from '@angular/core';
import { LanguagePipe } from '../../../language/language-pipe';
import { AnswerState } from '../../answer/answer-state';
import { AnswerView } from '../../answer/answer-view/answer-view';
import { SideStatus } from '../../side-questions/side-status/side-status';

/** A side question (/btw) and its answer, in the chat but out of its history. */
@Component({
  selector: 'mx-side-question',
  imports: [AnswerView, LanguagePipe, SideStatus],
  templateUrl: './side-question.html',
  styleUrl: './side-question.scss',
})
export class SideQuestion {
  readonly question = input.required<string>();
  readonly answer = input.required<AnswerState>();
  /** Its label: btw, or voiceSide for a question said to the voice. */
  readonly labelKey = input('btw');
}
