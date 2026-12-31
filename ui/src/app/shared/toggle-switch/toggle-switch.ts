import { Component, input, model } from '@angular/core';

/** An on / off switch. */
@Component({
  selector: 'mx-toggle-switch',
  templateUrl: './toggle-switch.html',
  styleUrl: './toggle-switch.scss',
})
export class ToggleSwitch {
  readonly checked = model.required<boolean>();
  /** What it switches, for screen readers. */
  readonly label = input('');
  /** It cannot be switched now. */
  readonly disabled = input(false);
}
