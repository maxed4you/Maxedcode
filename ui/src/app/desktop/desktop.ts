import { Service } from '@angular/core';

/** A Browser tab's state, as the desktop window reports it (desktop/electron/browser-tabs.js). */
export interface BrowserTabState {
  browser: 'state';
  id: string;
  url: string;
  title: string;
  back: boolean;
  forward: boolean;
  loading: boolean;
  error: string | null;
}

/** What desktop/electron/preload.js gives the page as window.maxedcodeDesktop. */
interface DesktopBridge {
  pickFolder(start: string, title: string): Promise<string | null>;
  pickFiles(start: string): Promise<string[]>;
  pathsOfFiles(files: File[]): string[];
  notify(title: string, text: string): void;
  setTheme(preference: string, isDark: boolean): void;
  browserTab(message: object): void;
  onBrowserTabState(callback: (state: BrowserTabState) => void): void;
}

declare global {
  interface Window {
    maxedcodeDesktop?: DesktopBridge;
  }
}

/**
 * The desktop window around the page (desktop/electron): folder and file dialogs, real paths of dropped files,
 * notifications, the title bar's theme and real browser tabs. In a plain browser tab there is no desktop window:
 * `available` is false and every method does nothing (dialogs answer "nothing picked").
 */
@Service()
export class Desktop {
  private readonly bridge = window.maxedcodeDesktop;

  /** True inside the desktop window, false in a plain browser tab. */
  readonly available = !!this.bridge;

  pickFolder(start: string, title: string): Promise<string | null> {
    return this.bridge ? this.bridge.pickFolder(start, title) : Promise.resolve(null);
  }

  pickFiles(start: string): Promise<string[]> {
    return this.bridge ? this.bridge.pickFiles(start) : Promise.resolve([]);
  }

  /** The real paths of dropped files, in the same order; [] in a browser tab (it only knows their names). */
  pathsOfFiles(files: FileList | File[]): string[] {
    return this.bridge ? this.bridge.pathsOfFiles(Array.from(files)) : [];
  }

  notify(title: string, text: string): void {
    this.bridge?.notify(title, text);
  }

  setTheme(preference: string, isDark: boolean): void {
    this.bridge?.setTheme(preference, isDark);
  }

  browserTab(message: object): void {
    this.bridge?.browserTab(message);
  }

  onBrowserTabState(callback: (state: BrowserTabState) => void): void {
    this.bridge?.onBrowserTabState(callback);
  }
}
