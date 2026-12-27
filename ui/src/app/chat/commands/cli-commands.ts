import { Service, inject, signal } from '@angular/core';
import { ServerApi } from '../../server/server-api';
import { CliCommand } from './interfaces/cli-command';

/** What GET /api/cli answers about a folder's skills and custom commands. */
interface CliAnswer {
  skills?: { name: string; description?: string }[];
  commands?: { name: string; description?: string }[];
  error?: string;
}

/** The skills and custom commands of the open chat's folder (Settings -> CLI commands): the "/" menu offers them. */
@Service()
export class CliCommands {
  private readonly server = inject(ServerApi);
  private folder: string | null = null;

  readonly list = signal<CliCommand[]>([]);

  /** Asks the server once per folder. */
  async load(folder: string): Promise<void> {
    if (folder === this.folder) return;
    this.folder = folder;
    const answer = await this.server.get<CliAnswer>('/api/cli?cwd=' + encodeURIComponent(folder)).catch(() => null);
    if (!answer || answer.error || folder !== this.folder) return;
    this.list.set([
      ...(answer.commands ?? []).map((c): CliCommand => ({ name: c.name, description: c.description ?? '', kind: 'command' })),
      ...(answer.skills ?? []).map((c): CliCommand => ({ name: c.name, description: c.description ?? '', kind: 'skill' })),
    ]);
  }

  has(name: string): boolean {
    return this.list().some((command) => command.name === name);
  }
}
