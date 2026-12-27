import { Component, ElementRef, afterNextRender, computed, inject, input, output, viewChild } from '@angular/core';
import { AgentSettings } from '../../../agent-settings/agent-settings';
import { SERVER_KINDS } from '../../../agent-settings/constants/server-kinds';
import { contextLabel, shortAddress, shortModelName } from '../../../agent-settings/model-names';
import { LanguagePipe } from '../../../language/language-pipe';
import { Layout } from '../../../layout/layout';
import { Icon } from '../../../shared/icon/icon';
import { ChatSession } from '../../session/chat-session';
import { EffortPicker } from '../effort-picker/effort-picker';

/**
 * The model button's popover: the chat's effort level, the model in use and where it runs, and the ways to the
 * connection settings and to running a model. Nothing here starts or stops a server (a stray click must not load a
 * big model): that is only in Settings -> Models and /local.
 */
@Component({
  selector: 'mx-model-menu',
  imports: [EffortPicker, Icon, LanguagePipe],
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
  private readonly card = viewChild.required<ElementRef<HTMLElement>>('card');

  readonly session = input.required<ChatSession>();
  /** The button it opens from: it sits above it, right-aligned. */
  readonly anchor = input.required<HTMLElement>();
  readonly closed = output<void>();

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

  protected closeOnClickOutside(event: MouseEvent): void {
    const target = event.target as Node;
    if (!this.card().nativeElement.contains(target) && !this.anchor().contains(target)) this.closed.emit();
  }

  private place(): void {
    const card = this.card().nativeElement;
    const button = this.anchor().getBoundingClientRect();
    card.style.top = Math.max(8, button.top - card.offsetHeight - 6) + 'px';
    card.style.left = Math.max(8, Math.min(button.right - card.offsetWidth, innerWidth - card.offsetWidth - 8)) + 'px';
  }
}
