import { Service, inject, signal } from '@angular/core';
import { ServerApi } from '../server/server-api';
import { CliAnswer } from './interfaces/cli-answer';

/**
 * What the agent's terminal commands keep for a folder — skills, custom commands, subagents, tools, MCP servers,
 * hooks, permission rules, memory files (GET /api/cli) — and the changes the window makes to them (POST /api/cli).
 * The "/" menu and Settings -> Tools, MCP, Hooks, Permissions, Memory read it.
 */
@Service()
export class FolderCli {
  private readonly server = inject(ServerApi);
  private folder: string | null = null;

  readonly data = signal<CliAnswer | null>(null);
  /** The last change that did not work. */
  readonly error = signal('');

  /** Reads the folder's lists (again when `fresh`, else once per folder). */
  async load(folder: string, fresh = false): Promise<void> {
    if (folder === this.folder && !fresh && this.data()) return;
    this.folder = folder;
    const answer = await this.server.get<CliAnswer>('/api/cli?cwd=' + encodeURIComponent(folder)).catch(() => null);
    if (folder !== this.folder || !answer) return;
    if (answer.error) this.error.set(answer.error);
    else this.data.set(answer);
  }

  /** The lists of the same folder read again (a file changed, a sign-in finished in the browser). */
  async reload(): Promise<void> {
    if (this.folder) await this.load(this.folder, true);
  }

  /** A change: { do: 'rule-add', kind: 'allow', rule: '...' } ... The answer is the lists as they are now. */
  async act(change: Record<string, unknown>): Promise<boolean> {
    const answer = await this.server
      .post<CliAnswer>('/api/cli', { cwd: this.folder, ...change })
      .catch((error): Partial<CliAnswer> => ({ error: String((error as Error).message ?? error) }));
    if (answer.error) {
      this.error.set(answer.error);
      return false;
    }
    this.error.set('');
    this.data.set(answer as CliAnswer);
    return true;
  }
}
