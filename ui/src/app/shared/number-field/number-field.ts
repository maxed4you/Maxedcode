import { Component, computed, input, output } from '@angular/core';
import { LanguagePipe } from '../../language/language-pipe';
import { Icon } from '../icon/icon';
import { stepNumber } from './step-number';

/** A number set with - and + (or typed); empty means the usual one, which is shown in grey and is where the steps start. */
@Component({
  selector: 'mx-number-field',
  imports: [Icon, LanguagePipe],
  templateUrl: './number-field.html',
  styleUrl: './number-field.scss',
})
export class NumberField {
  /** The value as text; '' = the usual one. */
  readonly value = input.required<string>();
  readonly usual = input('');
  readonly step = input(1);
  readonly min = input(0);
  readonly max = input(100);
  readonly disabled = input(false);
  readonly label = input('');
  /** The new value, '' for the usual one. */
  readonly changed = output<string>();

  protected readonly number = computed(() => Number(this.value() || this.usual()) || 0);

  protected by(direction: 1 | -1): void {
    this.changed.emit(String(stepNumber(this.number(), direction * this.step(), this.min(), this.max())));
  }

  protected typed(field: HTMLInputElement): void {
    const text = field.value.trim().replace(',', '.');
    const number = Number(text);
    if (text && !Number.isFinite(number)) field.value = this.value(); // not a number: as it was
    else this.changed.emit(text && String(Math.max(this.min(), Math.min(this.max(), number))));
  }
}
