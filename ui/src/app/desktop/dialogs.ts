import { Service, inject } from '@angular/core';
import { ServerApi } from '../server/server-api';
import { Desktop } from './desktop';

/**
 * The system's folder and file dialogs: the app window shows its own over the window; in a browser tab the server
 * shows them on its PC (POST /api/pick-folder, /api/pick-file).
 */
@Service()
export class Dialogs {
  private readonly desktop = inject(Desktop);
  private readonly server = inject(ServerApi);

  /** The folder picked, or null when the dialog was closed. */
  async pickFolder(start: string, title: string): Promise<string | null> {
    if (this.desktop.available) return this.desktop.pickFolder(start, title).catch(() => null);
    const answer = await this.server.post<{ path?: string | null }>('/api/pick-folder', { start, title });
    return answer.path ?? null;
  }

  /** The files picked (none when the dialog was closed). */
  async pickFiles(start: string): Promise<string[]> {
    if (this.desktop.available) return this.desktop.pickFiles(start).catch(() => []);
    const answer = await this.server.post<{ paths?: string[] }>('/api/pick-file', { start });
    return answer.paths ?? [];
  }
}
