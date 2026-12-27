import { Service, inject } from '@angular/core';
import { ServerApi } from '../../server/server-api';
import { WindowSettings } from '../../window-settings/window-settings';
import { ChatSession } from './chat-session';
import { SavedChat } from './interfaces/saved-chat';
import { transcriptEntries } from './transcript';

/** Reads a chat the server keeps into its session: its messages, its times, and the view they make. */
@Service()
export class SavedChats {
  private readonly server = inject(ServerApi);
  private readonly settings = inject(WindowSettings);

  /** -> what the server answered (a turn may still run in it: running, prompt, started). */
  async load(session: ChatSession): Promise<SavedChat> {
    const id = session.id() ?? '';
    const saved = await this.server.get<SavedChat>(
      '/api/session?id=' + encodeURIComponent(id) + '&cwd=' + encodeURIComponent(session.cwd()),
    );
    session.items = saved.items ?? [];
    session.times = saved.times ?? null;
    const fold = this.settings.get('fold', 'done') === 'done';
    session.entries.set(transcriptEntries(session.items, session.times, fold));
    session.stats.set(session.countTurns());
    return saved;
  }
}
