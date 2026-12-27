import { Service, inject, signal } from '@angular/core';
import { ServerApi } from '../server/server-api';

/**
 * What the user picks in the window (theme, language, font size, how turns are shown, the projects ...): kept in
 * ~/.maxedcode/app-config.json, one key each, so it can be edited by hand too. The file is read once when the
 * window starts; a change here is saved at once.
 *
 * What the window remembers by itself on the way (drafts, open panel tabs, unseen chats) is not a setting and
 * stays in the window's own storage (see WindowMemory).
 */
@Service()
export class WindowSettings {
  private readonly server = inject(ServerApi);
  private readonly values = signal<Record<string, unknown>>({});

  /** Reads the settings file (before the window starts). */
  async load(): Promise<void> {
    this.values.set(await this.server.get<Record<string, unknown>>('/api/app-config'));
  }

  /** A setting, or `fallback` when it is not set. Read inside a template or computed(), it follows changes. */
  get<T>(key: string, fallback: T): T {
    const value = this.values()[key];
    return value === undefined ? fallback : (value as T);
  }

  /** Sets a setting and saves it into the file (null removes it: the default again). */
  set(key: string, value: unknown): Promise<void> {
    this.values.update((all) => {
      const changed = { ...all };
      if (value === null) delete changed[key];
      else changed[key] = value;
      return changed;
    });
    return this.server.post('/api/app-config', { key, value });
  }
}
