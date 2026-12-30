import { Component, afterNextRender, computed, inject, input, viewChild } from '@angular/core';
import { AgentSettings } from '../../../agent-settings/agent-settings';
import { LanguagePipe } from '../../../language/language-pipe';
import { Icon } from '../../../shared/icon/icon';
import { ChatSession } from '../../session/chat-session';
import { Seats } from '../../session/seats';
import { EffortTrack } from '../effort-track/effort-track';
import { fitEffort } from '../fit-effort';

/**
 * The chat's effort level as a track to slide along, over the levels the model has. "By default" goes back to the
 * level of Settings -> Answers.
 */
@Component({
  selector: 'mx-effort-picker',
  imports: [EffortTrack, Icon, LanguagePipe],
  templateUrl: './effort-picker.html',
  styleUrl: './effort-picker.scss',
})
export class EffortPicker {
  private readonly agentSettings = inject(AgentSettings);
  private readonly seats = inject(Seats);
  private readonly track = viewChild.required(EffortTrack);

  readonly session = input.required<ChatSession>();

  protected readonly levels = this.agentSettings.efforts;
  /** The model has no "off": said under the track, or people look for it. */
  protected readonly alwaysThinks = computed(() => !this.levels().includes('off'));
  protected readonly defaultLevel = computed(() => fitEffort(this.agentSettings.defaultEffort(), this.levels()));
  /** The level in use: the chat's own, else the default, as the model has it. */
  protected readonly level = computed(() => fitEffort(this.session().effort() || this.agentSettings.defaultEffort(), this.levels()));

  constructor() {
    afterNextRender(() => this.track().focus());
  }

  protected moved(level: string): void {
    this.seats.setEffort(this.session(), level);
  }

  protected byDefault(): void {
    this.seats.setEffort(this.session(), '');
  }
}
