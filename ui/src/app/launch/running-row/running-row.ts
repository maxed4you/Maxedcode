import { Component, inject, input } from '@angular/core';
import { shortAddress } from '../../agent-settings/model-names';
import { LanguagePipe } from '../../language/language-pipe';
import { Launcher } from '../launcher';

@Component({
  imports: [LanguagePipe],
  selector: 'mx-running-row',
  styleUrl: './running-row.scss',
  templateUrl: './running-row.html',
})
/** A server that runs and that no program here starts: "Remember" reads its start from its process and keeps it. */
export class RunningRow {
  protected readonly launcher = inject(Launcher);
  protected readonly shortAddress = shortAddress;

  readonly running = input.required<{ label?: string; model?: string; base: string }>();
}
