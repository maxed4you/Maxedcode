import { Component, computed, inject, input, signal } from '@angular/core';
import { LanguagePipe } from '../../../language/language-pipe';
import { Panel } from '../../../panel/panel';
import { ServerApi } from '../../../server/server-api';
import { TrustRequest } from '../interfaces/trust-request';

/** The answer of POST /api/trust. */
interface TrustAnswer {
  trusted?: boolean;
  error?: string;
}

/**
 * A project's own settings were left out (maxedcode/settings/trust.py): what they ask for, and the button that trusts the
 * folder (POST /api/trust). Its settings file can be looked at first.
 */
@Component({
  selector: 'mx-trust-card',
  imports: [LanguagePipe],
  templateUrl: './trust-card.html',
  styleUrl: './trust-card.scss',
})
export class TrustCard {
  private readonly server = inject(ServerApi);
  private readonly panel = inject(Panel);

  readonly request = input.required<TrustRequest>();

  protected readonly state = signal<'asking' | 'sending' | 'trusted' | 'failed'>('asking');
  /** The commands in its skills are said in the user's language; other keys are settings names. */
  protected readonly hasSettings = computed(() => this.request().keys.some((key) => key !== 'commands in its skills'));

  protected async trust(): Promise<void> {
    this.state.set('sending');
    try {
      const answer = await this.server.post<TrustAnswer>('/api/trust', { cwd: this.request().folder });
      this.state.set(answer.trusted ? 'trusted' : 'failed');
    } catch {
      this.state.set('failed');
    }
  }

  protected showSettings(): void {
    void this.panel.openPath(this.request().folder.replace(/[\\/]+$/, '') + '/.maxedcode/settings.json');
  }
}
