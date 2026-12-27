import { Component, inject } from '@angular/core';
import { LanguagePipe } from '../../language/language-pipe';
import { Updates } from '../updates';

/** Over the whole window while a new version installs: the server is away until it starts again. */
@Component({
  selector: 'mx-update-veil',
  imports: [LanguagePipe],
  templateUrl: './update-veil.html',
  styleUrl: './update-veil.scss',
})
export class UpdateVeil {
  protected readonly updates = inject(Updates);
}
