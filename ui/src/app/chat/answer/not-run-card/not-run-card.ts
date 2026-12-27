import { Component, computed, inject, input, signal } from '@angular/core';
import { Language } from '../../../language/language';
import { LanguagePipe } from '../../../language/language-pipe';
import { Layout } from '../../../layout/layout';
import { Panel } from '../../../panel/panel';
import { ServerApi } from '../../../server/server-api';
import { Toasts } from '../../../shared/toast/toasts';
import { OpenChats } from '../../session/open-chats';
import { ToolStep } from '../tool-step';

/** Why maxedcode did not run a step (the window cannot ask before it), and the one thing that helps. */
type Reason = 'mcp' | 'rule' | 'danger' | null;

/**
 * A step maxedcode did not run because nobody could confirm it: what to do. An MCP tool can be allowed by a rule; a
 * rule that says "ask" can be changed in the rules; a dangerous command can be run by the user in a terminal.
 */
@Component({
  selector: 'mx-not-run-card',
  imports: [LanguagePipe],
  templateUrl: './not-run-card.html',
  styleUrl: './not-run-card.scss',
})
export class NotRunCard {
  private readonly server = inject(ServerApi);
  private readonly openChats = inject(OpenChats);
  private readonly language = inject(Language);
  private readonly toasts = inject(Toasts);
  private readonly layout = inject(Layout);
  private readonly panel = inject(Panel);

  readonly step = input.required<ToolStep>();

  protected readonly allowed = signal(false);
  protected readonly reason = computed<Reason>(() => {
    const result = this.step().result();
    if (/MCP tools may have side effects/.test(result)) return 'mcp';
    if (/permission rule requires approval/.test(result)) return 'rule';
    const isShell = this.step().name === 'powershell' || this.step().name === 'bash';
    return isShell && this.step().args['command'] ? 'danger' : null;
  });

  protected async allowTool(): Promise<void> {
    const answer = await this.server.post<{ error?: string }>('/api/cli', {
      cwd: this.openChats.current().cwd(),
      do: 'rule-add',
      kind: 'allow',
      rule: this.step().name,
    });
    if (answer.error) {
      this.toasts.show(answer.error);
      return;
    }
    this.allowed.set(true);
    this.toasts.show(this.language.text('nrAllowed'));
  }

  protected openRules(): void {
    this.layout.openSettings('cli');
  }

  protected runInTerminal(): void {
    this.panel.runInTerminal(String(this.step().args['command']));
  }
}
