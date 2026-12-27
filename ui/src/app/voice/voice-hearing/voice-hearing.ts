import { Component, inject } from '@angular/core';
import { LanguagePipe } from '../../language/language-pipe';
import { Voice } from '../voice';

/** In a talk, the words of the phrase being said so far, over the input: they grow as the voice recognizes them. */
@Component({
  selector: 'mx-voice-hearing',
  imports: [LanguagePipe],
  templateUrl: './voice-hearing.html',
  styleUrl: './voice-hearing.scss',
})
export class VoiceHearing {
  protected readonly voice = inject(Voice);
}
