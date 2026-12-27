import { Component } from '@angular/core';
import { LanguagePipe } from '../../language/language-pipe';
import { logoRows } from './logo-rows';

/** The block logo of the terminal: a large "maxed" in an orange gradient, a small "code" on its baseline, the motto. */
@Component({
  selector: 'mx-logo',
  imports: [LanguagePipe],
  templateUrl: './logo.html',
  styleUrl: './logo.scss',
})
export class Logo {
  protected readonly rows = logoRows('maxed');
}
