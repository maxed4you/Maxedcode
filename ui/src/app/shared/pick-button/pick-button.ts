import { Component, computed, inject, input, model } from '@angular/core';
import { FormValueControl } from '@angular/forms/signals';
import { Icon } from '../icon/icon';
import { Menus } from '../menu/menus';
import { PickOption } from './interfaces/pick-option';

/**
 * A button that shows the value chosen and opens a menu of the choices (a long one gets a search field). It is a
 * form control too: `<mx-pick-button [formField]="form.kind" ...>`.
 */
@Component({
  selector: 'mx-pick-button',
  imports: [Icon],
  templateUrl: './pick-button.html',
  styleUrl: './pick-button.scss',
})
export class PickButton implements FormValueControl<string> {
  private readonly menus = inject(Menus);

  readonly options = input.required<PickOption[]>();
  readonly value = model.required<string>();
  readonly small = input(false);

  protected readonly label = computed(() => this.options().find((option) => option.value === this.value())?.label ?? this.value());

  protected open(button: HTMLElement): void {
    this.menus.show(
      button,
      this.options().map((option) => ({
        label: option.label,
        checked: option.value === this.value(),
        run: () => this.value.set(option.value),
      })),
      { align: 'right' },
    );
  }
}
