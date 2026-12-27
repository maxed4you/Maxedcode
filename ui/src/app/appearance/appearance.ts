import { DOCUMENT, Service, computed, effect, inject, signal } from '@angular/core';
import { Desktop } from '../desktop/desktop';
import { Language } from '../language/language';
import { WindowSettings } from '../window-settings/window-settings';
import { Theme } from './interfaces/theme';


const SMALLEST_FONT = 10;
const LARGEST_FONT = 22;
const DARK_SYSTEM = '(prefers-color-scheme: dark)';

/**
 * How the window looks: the theme (dark, light or the system's) and the chat's font size, both settings of
 * app-config.json. They are put on the page itself (data-theme, --chat-size, lang) and the desktop window
 * matches its title bar.
 */
@Service()
export class Appearance {
  private readonly settings = inject(WindowSettings);
  private readonly language = inject(Language);
  private readonly desktop = inject(Desktop);
  private readonly page = inject(DOCUMENT).documentElement;
  private readonly systemIsDark = signal(matchMedia(DARK_SYSTEM).matches);

  readonly theme = computed(() => this.settings.get<Theme>('theme', 'dark'));
  readonly fontSize = computed(() => this.settings.get('fontSize', 14));
  readonly dark = computed(() => this.theme() === 'dark' || (this.theme() === 'system' && this.systemIsDark()));

  constructor() {
    matchMedia(DARK_SYSTEM).addEventListener('change', (event) => this.systemIsDark.set(event.matches));
    effect(() => this.showOnThePage());
  }

  setTheme(theme: Theme): void {
    void this.settings.set('theme', theme);
  }

  setFontSize(size: number): void {
    void this.settings.set('fontSize', Math.max(SMALLEST_FONT, Math.min(LARGEST_FONT, Math.round(size) || 14)));
  }

  /** Ctrl + and Ctrl -: one step bigger or smaller. */
  stepFontSize(step: number): void {
    this.setFontSize(this.fontSize() + step);
  }

  private showOnThePage(): void {
    this.page.dataset['theme'] = this.dark() ? 'dark' : 'light';
    this.page.lang = this.language.code();
    this.page.style.setProperty('--chat-size', this.fontSize() + 'px');
    this.desktop.setTheme(this.theme(), this.dark());
  }
}
