import { Component, computed, inject } from '@angular/core';
import { LanguagePipe } from '../../language/language-pipe';
import { Icon } from '../../shared/icon/icon';
import { Voice } from '../voice';

@Component({
  imports: [Icon, LanguagePipe],
  selector: 'mx-voice-buttons',
  styleUrl: './voice-buttons.scss',
  templateUrl: './voice-buttons.html',
})
/**
 * The two voice buttons by the input: the wave connects the chat to the voice (it pulses while the voice listens
 * or speaks), the microphone dictates into the input, or during a talk mutes the microphone.
 */
export class VoiceButtons {
  protected readonly voice = inject(Voice);

  protected readonly muted = computed(() => this.voice.attached() && this.voice.state() === 'off');
  protected readonly micKey = computed(() => (!this.voice.attached() ? 'voiceDictate' : this.muted() ? 'voiceUnmute' : 'voiceMute'));
  /** "v-": a bare "think" class would be the chat's reasoning block. */
  protected readonly talkClass = computed(() =>
    this.voice.attached() ? 'on v-' + this.voice.state() : this.voice.starting() ? 'starting' : '',
  );
}
