import { Service } from '@angular/core';
import { BrowserTabState } from './interfaces/browser-tab-state';

/** What desktop/electron/preload.js gives the page as window.maxedcodeDesktop. */
interface DesktopBridge {
  pickFolder(start: string, title: string): Promise<string | null>;
  pickFiles(start: string): Promise<string[]>;
  pathsOfFiles(files: File[]): string[];
  notify(title: string, text: string): void;
  setTheme(preference: string, isDark: boolean): void;
  browserTab(message: object): void;
  grabBrowserTab?(id: string, what: 'text' | 'picture'): Promise<string | Uint8Array | null>;
  onBrowserTabState(callback: (state: BrowserTabState) => void): void;
  onCloseAsked(answer: (running: number, model: string) => Promise<string>): void;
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

  /** The text of a browser tab: what is selected there, else the whole page's. */
  async textOfBrowserTab(id: string): Promise<string> {
    const text = await this.bridge?.grabBrowserTab?.(id, 'text');
    return typeof text === 'string' ? text : '';
  }

  /** What a browser tab shows, as a PNG file; null when the window could not take it. */
  async pictureOfBrowserTab(id: string, name: string): Promise<File | null> {
    const png = await this.bridge?.grabBrowserTab?.(id, 'picture');
    return png && typeof png !== 'string' ? new File([new Uint8Array(png)], name, { type: 'image/png' }) : null;
  }

  /** The window asks before it closes while turns run: `answer` gives stop | background | cancel. */
  onCloseAsked(answer: (running: number, model: string) => Promise<string>): void {
    this.bridge?.onCloseAsked?.(answer);
  }

  onBrowserTabState(callback: (state: BrowserTabState) => void): void {
    this.bridge?.onBrowserTabState(callback);
  }
}
