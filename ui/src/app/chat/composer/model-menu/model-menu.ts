import { Component, ElementRef, Injector, afterNextRender, computed, inject, input, output, signal, viewChild } from '@angular/core';
import { AgentSettings } from '../../../agent-settings/agent-settings';
import { ModelServerState } from '../../../agent-settings/model-server-state';
import { SERVER_KINDS } from '../../../agent-settings/constants/server-kinds';
import { contextLabel, shortAddress, shortModelName } from '../../../agent-settings/model-names';
import { LanguagePipe } from '../../../language/language-pipe';
import { Launcher } from '../../../launch/launcher';
import { QuickStart } from '../../../launch/quick-start/quick-start';
import { StartQuestion } from '../../../launch/start-question';
import { Layout } from '../../../layout/layout';
import { Icon } from '../../../shared/icon/icon';
import { ChatSession } from '../../session/chat-session';
import { EffortPicker } from '../effort-picker/effort-picker';

/**
 * The model button's popover: the chat's effort level, the model in use and where it runs, and the ways to the
 * connection settings and to running a model: the small start window (QuickStart) takes the menu's place. It asks
 * before it starts anything: a stray click must not load a big model or close the one that works.
 */
@Component({
  selector: 'mx-model-menu',
  imports: [EffortPicker, Icon, LanguagePipe, QuickStart],
  templateUrl: './model-menu.html',
  styleUrl: './model-menu.scss',
  host: {
    '(document:mousedown)': 'closeOnClickOutside($event)',
    '(document:keydown.escape)': 'closed.emit()',
    '(window:resize)': 'closed.emit()',
  },
})
export class ModelMenu {
  private readonly agentSettings = inject(AgentSettings);
  private readonly layout = inject(Layout);
  private readonly injector = inject(Injector);
  private readonly question = inject(StartQuestion);
  protected readonly launcher = inject(Launcher);
  private readonly card = viewChild.required<ElementRef<HTMLElement>>('card');

  readonly session = input.required<ChatSession>();
  /** The button it opens from: it sits above it, right-aligned. */
  readonly anchor = input.required<HTMLElement>();
  readonly closed = output<void>();
  /** A model started from here that still runs: it does not stop with the window, so it is turned off here. */
  protected readonly ours = inject(ModelServerState).ours;
  /** The small start window is shown in the menu's place. */
  protected readonly starting = signal(false);

  protected readonly modelServer = this.agentSettings.modelServer;
  protected readonly modelName = computed(() => {
    const model = this.agentSettings.model();
    return model && model !== 'local' ? shortModelName(model) : '';
  });
  /** Which program runs it and its context window ("LM Studio · 32K"). */
  protected readonly where = computed(() => {
    const server = this.modelServer();
    if (!server) return '';
    return [SERVER_KINDS[server.kind] ?? '', server.online && server.ctx ? contextLabel(server.ctx) : ''].filter(Boolean).join(' · ');
  });
  /** The tooltip: the model as people name it (never the path of its files) and the server's address. */
  protected readonly fullName = computed(() => [this.modelName(), shortAddress(this.agentSettings.address())].filter(Boolean).join('\n'));

  constructor() {
    afterNextRender(() => this.place());
  }

  protected open(section: string): void {
    this.closed.emit();
    this.layout.openSettings(section);
  }

  protected turnOff(base: string): void {
    this.closed.emit();
    void this.question.turnOff(base);
  }

  protected showStart(on: boolean): void {
    this.starting.set(on);
    afterNextRender(() => this.place(), { injector: this.injector });
  }

  protected closeOnClickOutside(event: MouseEvent): void {
    const target = event.target as Element;
    if (target.closest('.cdk-overlay-container')) return; // the question before a start lies over the menu
    if (!this.card().nativeElement.contains(target) && !this.anchor().contains(target)) this.closed.emit();
  }

  private place(): void {
    const card = this.card().nativeElement;
    const button = this.anchor().getBoundingClientRect();
    // it stands on the button and grows upwards, as far as the window goes
    card.style.bottom = innerHeight - button.top + 6 + 'px';
    card.style.maxHeight = Math.max(0, button.top - 14) + 'px';
    card.style.left = Math.max(8, Math.min(button.right - card.offsetWidth, innerWidth - card.offsetWidth - 8)) + 'px';
  }
}
