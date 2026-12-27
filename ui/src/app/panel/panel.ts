import { Service, inject } from '@angular/core';
import { Language } from '../language/language';
import { ServerApi } from '../server/server-api';
import { Toasts } from '../shared/toast/toasts';

/** What GET /api/mtime answers about a path. */
interface PathInfo {
  mtime: number | null;
  dir?: boolean;
}

/**
 * The right panel: what the chat asks of it (open a file or folder that was mentioned, run a command in a
 * terminal). Until the panel itself is ported (ui/PORTING.md, "Right panel"), a path opens in the system's app
 * and a command is copied for the user's own terminal.
 */
@Service()
export class Panel {
  private readonly server = inject(ServerApi);
  private readonly language = inject(Language);
  private readonly toasts = inject(Toasts);

  /** A path the chat mentioned: a folder or a file. */
  async openPath(path: string): Promise<void> {
    const info = await this.server.get<PathInfo>('/api/mtime?path=' + encodeURIComponent(path));
    if (!info || info.mtime === null) {
      this.toasts.show(this.language.text('notFound') + ': ' + path);
      return;
    }
    await this.server.post('/api/open', { path, app: 'explorer' });
  }

  /** A one-line command of a code block, to run in a terminal. */
  async runInTerminal(command: string): Promise<void> {
    await navigator.clipboard.writeText(command).catch(() => undefined);
    this.toasts.show(this.language.text('copied'));
  }
}
