import { Component, input, output } from '@angular/core';
import { LanguagePipe } from '../../../language/language-pipe';
import { Icon } from '../../../shared/icon/icon';

/** Text the user selected and asked about: a card in the input (removable) and above the sent message. */
@Component({
  selector: 'mx-quote-card',
  imports: [Icon, LanguagePipe],
  templateUrl: './quote-card.html',
  styleUrl: './quote-card.scss',
})
export class QuoteCard {
  readonly text = input.required<string>();
  readonly removable = input(false);
  readonly removed = output<void>();
}
