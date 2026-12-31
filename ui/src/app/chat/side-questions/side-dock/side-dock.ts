import { Component, inject, input } from '@angular/core';
import { LanguagePipe } from '../../../language/language-pipe';
import { Icon } from '../../../shared/icon/icon';
import { AnswerView } from '../../answer/answer-view/answer-view';
import { ChatSession } from '../../session/chat-session';
import { SideQuestions } from '../side-questions';
import { SideStatus } from '../side-status/side-status';

/** The chat's side questions (/btw) as cards between the chat and the input: neither of them is covered. */
@Component({
  selector: 'mx-side-dock',
  imports: [AnswerView, Icon, LanguagePipe, SideStatus],
  templateUrl: './side-dock.html',
  styleUrl: './side-dock.scss',
})
export class SideDock {
  protected readonly sideQuestions = inject(SideQuestions);

  readonly session = input.required<ChatSession>();
}
