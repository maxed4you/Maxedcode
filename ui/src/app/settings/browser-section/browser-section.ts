import { Component, OnInit, inject, signal } from '@angular/core';
import { LanguagePipe } from '../../language/language-pipe';
import { ServerApi } from '../../server/server-api';
import { copyText } from '../../shared/clipboard';
import { ToggleSwitch } from '../../shared/toggle-switch/toggle-switch';
import { LinkLine } from '../link-line/link-line';
import { SectionHead } from '../section-head/section-head';
import { SettingRow } from '../setting-row/setting-row';
import { SettingsGroup } from '../settings-group/settings-group';

/** What GET / POST /api/browser answers (python -m maxedcode.chrome status). */
interface BrowserState {
  on: boolean;
  /** The browsers whose extension is connected now. */
  connected?: string[];
  /** The extension's folder, to load it unpacked. */
  extension?: string;
  error?: string;
}

/**
 * Settings -> Browser: the agent works in the user's own Chrome or Edge through maxedcode's extension
 * (agent/maxedcode/chrome). On: the steps to load the extension until it is connected.
 */
@Component({
  imports: [LanguagePipe, LinkLine, SectionHead, SettingRow, SettingsGroup, ToggleSwitch],
  selector: 'mx-browser-section',
  styleUrl: './browser-section.scss',
  templateUrl: './browser-section.html',
})
export class BrowserSection implements OnInit {
  private readonly server = inject(ServerApi);

  /** null while it asks. */
  protected readonly state = signal<BrowserState | null>(null);
  protected readonly copied = signal(false);

  ngOnInit(): void {
    void this.ask();
  }

  protected async ask(change?: string): Promise<void> {
    this.state.set(null);
    const answer = change
      ? await this.server.post<BrowserState>('/api/browser', { do: change }).catch((error) => ({ on: false, error: String(error.message ?? error) }))
      : await this.server.get<BrowserState>('/api/browser').catch((error) => ({ on: false, error: String(error.message ?? error) }));
    this.state.set(answer);
  }

  /** "guide" opens the browser's extension page; "reveal" shows the extension's folder. */
  protected tell(what: 'guide' | 'reveal'): void {
    this.server.post('/api/browser', { do: what }).catch(() => undefined);
  }

  protected async copyFolder(folder: string): Promise<void> {
    this.copied.set(await copyText(folder));
  }
}
