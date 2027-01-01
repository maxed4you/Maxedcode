import { Component, computed, inject, input, signal } from '@angular/core';
import { LanguagePipe } from '../../../language/language-pipe';
import { ServerApi } from '../../../server/server-api';
import { EDIT_TOOLS } from '../constants/edit-tools';
import { DiffView } from '../diff-view/diff-view';
import { ApprovalRequest } from '../interfaces/approval-request';
import { editLines } from '../step-info';

const LONGEST_BODY = 4000;

/**
 * Manual / Accept edits: a step waits for the user's answer. Yes, always (this tool, or every cloud task), or no;
 * the turn goes on once the server has the answer (POST /api/approve).
 */
@Component({
  selector: 'mx-approval-card',
  imports: [DiffView, LanguagePipe],
  templateUrl: './approval-card.html',
  styleUrl: './approval-card.scss',
})
export class ApprovalCard {
  private readonly server = inject(ServerApi);

  readonly request = input.required<ApprovalRequest>();

  protected readonly sent = signal(false);
  protected readonly isEdit = computed(() => EDIT_TOOLS.has(this.request().tool));
  protected readonly isCloud = computed(() => this.request().tool === 'cloud_code');
  /** On a page the same number is another button tomorrow: what cannot be taken back is asked about every time. */
  protected readonly noAlways = computed(() => this.request().tool === 'browser' && !!this.request().input['mark']);
  /** The texts.csv key of what it is about to do. */
  protected readonly actionKey = computed(() => {
    const tool = this.request().tool;
    if (this.isEdit()) return 'apEdit';
    if (tool === 'powershell' || tool === 'bash') return 'apCommand';
    if (tool === 'py_run') return 'apPython';
    if (this.request().input['mark']) return 'apIrreversible';
    if (tool === 'browser') return 'apBrowser';
    if (tool === 'computer') return 'apComputer';
    if (this.isCloud()) return 'apCloud';
    return tool.startsWith('mcp__') ? 'apMcp' : 'apTool';
  });
  protected readonly lines = computed(() => (this.isEdit() ? editLines(this.request().tool, this.request().input) : []));
  protected readonly body = computed(() => {
    const input = this.request().input;
    const shown = input['told'] ?? input['command'] ?? input['code'] ?? input['path'] ?? input['url'] ?? input['task'] ?? JSON.stringify(input, null, 1);
    return String(shown).slice(0, LONGEST_BODY);
  });
  /** The texts.csv key of how it was answered. */
  protected readonly answeredKey = computed(() => {
    const decision = this.request().decision;
    if (decision === 'deny') return 'apDenied';
    if (decision !== 'always') return 'apAllowed';
    return this.isCloud() ? 'apCloudAlwaysDone' : 'apAlwaysDone';
  });

  protected answer(decision: 'allow' | 'always' | 'deny'): void {
    this.sent.set(true);
    this.server.post('/api/approve', { id: this.request().id, decision }).catch(() => this.sent.set(false));
  }
}
