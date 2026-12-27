import { Service } from '@angular/core';

/**
 * What the window remembers by itself on the way: drafts, open panel tabs, unseen chats, the width of the
 * sidebar ... It is not a setting the user picks (those are in WindowSettings, app-config.json), so it stays in the
 * window's own storage (localStorage, under "mx.<key>").
 */
@Service()
export class WindowMemory {
  get<T>(key: string, fallback: T): T {
    try {
      const saved = localStorage.getItem('mx.' + key);
      return saved === null ? fallback : (JSON.parse(saved) as T);
    } catch {
      return fallback;
    }
  }

  set(key: string, value: unknown): void {
    try {
      localStorage.setItem('mx.' + key, JSON.stringify(value));
    } catch {
      // full or off: the window just forgets it
    }
  }
}
