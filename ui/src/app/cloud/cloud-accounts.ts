import { Service, inject, signal } from '@angular/core';
import { Language } from '../language/language';
import { ServerApi } from '../server/server-api';
import { CloudAnswer } from './interfaces/cloud-answer';

/**
 * The accounts of the /cloud helper: any number of keys of any providers (on a quota error the next key is used),
 * the default one first. Only the task goes out to a cloud, never the project's code.
 */
@Service()
export class CloudAccounts {
  private readonly server = inject(ServerApi);
  private readonly language = inject(Language);

  readonly data = signal<CloudAnswer | null>(null);
  /** What the last change said: an error, or a test's result (`ok`). */
  readonly note = signal<{ text: string; ok: boolean } | null>(null);
  /** The id of the account whose models are being asked now ('' = none): it takes up to a minute. */
  readonly testing = signal('');

  async load(): Promise<void> {
    this.data.set(await this.server.get<CloudAnswer>('/api/cloud').catch(() => null));
  }

  /** Asks every model of an account for one word: which of them answer. */
  async test(id: string): Promise<void> {
    if (this.testing()) return;
    this.testing.set(id);
    await this.act({ do: 'test', id });
    this.testing.set('');
  }

  /** A change: { do: 'add' | 'remove' | 'default' | 'test' | 'refresh' | 'model' | 'options' | 'note', ... }. */
  async act(change: Record<string, unknown>): Promise<boolean> {
    const answer = await this.server.post<CloudAnswer>('/api/cloud', change).catch(() => null);
    if (!answer) {
      this.note.set({ text: this.language.text('opFailed'), ok: false });
      return false;
    }
    if (answer.accounts) this.data.set(answer);
    this.note.set(answer.error || answer.test ? { text: answer.error || answer.test!, ok: !answer.error } : null);
    return !answer.error;
  }
}
