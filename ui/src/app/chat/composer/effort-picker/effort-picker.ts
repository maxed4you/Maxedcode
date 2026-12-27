import { Component, ElementRef, afterNextRender, computed, inject, input, viewChild } from '@angular/core';
import { AgentSettings } from '../../../agent-settings/agent-settings';
import { LanguagePipe } from '../../../language/language-pipe';
import { Icon } from '../../../shared/icon/icon';
import { ChatSession } from '../../session/chat-session';
import { Seats } from '../../session/seats';
import { fitEffort } from '../fit-effort';

/**
 * The chat's effort level as a "Faster - Smarter" slider over the levels the model has. "By default" goes back to
 * the level of Settings -> maxedcode.
 */
@Component({
  selector: 'mx-effort-picker',
  imports: [Icon, LanguagePipe],
  templateUrl: './effort-picker.html',
  styleUrl: './effort-picker.scss',
})
export class EffortPicker {
  private readonly agentSettings = inject(AgentSettings);
  private readonly seats = inject(Seats);
  private readonly slider = viewChild<ElementRef<HTMLInputElement>>('slider');

  readonly session = input.required<ChatSession>();

  protected readonly levels = this.agentSettings.efforts;
  protected readonly defaultLevel = computed(() => fitEffort(this.agentSettings.defaultEffort(), this.levels()));
  /** The level in use: the chat's own, else the default, as the model has it. */
  protected readonly level = computed(() => fitEffort(this.session().effort() || this.agentSettings.defaultEffort(), this.levels()));
  protected readonly position = computed(() => Math.max(0, this.levels().indexOf(this.level())));

  constructor() {
    afterNextRender(() => this.slider()?.nativeElement.focus());
  }

  protected moved(position: string): void {
    this.seats.setEffort(this.session(), this.levels()[+position]);
  }

  protected byDefault(): void {
    this.seats.setEffort(this.session(), '');
  }
}
