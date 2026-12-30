import { Component, input, model } from '@angular/core';
import { PickOption } from '../pick-button/interfaces/pick-option';

/** A few short choices side by side, one of them on: every choice is seen, one click picks. More than four: PickButton. */
@Component({
  selector: 'mx-choice-bar',
  templateUrl: './choice-bar.html',
  styleUrl: './choice-bar.scss',
})
export class ChoiceBar {
  readonly options = input.required<PickOption[]>();
  readonly value = model.required<string>();
  /** What is chosen, for screen readers. */
  readonly label = input('');
}
