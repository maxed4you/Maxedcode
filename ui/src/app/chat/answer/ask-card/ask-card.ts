import { Component, input, output, signal } from '@angular/core';
import { LanguagePipe } from '../../../language/language-pipe';

/**
 * The agent's question (ask_user ends its turn): its options as buttons; the one picked goes as the next message.
 * A typed answer works too.
 */
@Component({
  selector: 'mx-ask-card',
  imports: [LanguagePipe],
  templateUrl: './ask-card.html',
  styleUrl: './ask-card.scss',
})
export class AskCard {
  readonly options = input.required<string[]>();
  readonly picked = output<string>();

  protected readonly chosen = signal<string | null>(null);

  protected pick(option: string): void {
    this.chosen.set(option);
    this.picked.emit(option);
  }
}
