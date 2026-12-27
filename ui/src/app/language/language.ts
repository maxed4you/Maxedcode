import { Service, inject, signal } from '@angular/core';
import { ServerApi } from '../server/server-api';
import { WindowSettings } from '../window-settings/window-settings';

/** One language the interface has: its code and its own name ("en", "English"). */
export interface LanguageChoice {
  code: string;
  name: string;
}

/** What GET /api/texts answers: every text of one language from maxedcode/texts.csv. */
interface TextsAnswer {
  lang: string;
  texts: Record<string, string>;
  languages: LanguageChoice[];
}

/** {name} placeholders filled in: fillIn('{n} of {of}', { n: 1, of: 4 }) -> '1 of 4'. */
export function fillIn(text: string, values?: Record<string, string | number>): string {
  let filled = text;
  for (const [name, value] of Object.entries(values ?? {})) {
    filled = filled.split(`{${name}}`).join(String(value));
  }
  return filled;
}

/** The system's language when nothing is picked yet: Russian for a Russian system, English for any other. */
export function systemLanguage(): string {
  return /^ru\b/i.test(navigator.language || '') ? 'ru' : 'en';
}

/**
 * The interface texts in the language shown now. They all live in maxedcode/texts.csv (key, en, ru, ...);
 * the server reads it and sends the texts of one language. Templates show a text with the `language` pipe,
 * code with text().
 */
@Service()
export class Language {
  private readonly server = inject(ServerApi);
  private readonly settings = inject(WindowSettings);
  private readonly texts = signal<Record<string, string>>({});

  /** The code of the language shown now. */
  readonly code = signal('en');
  /** Every language texts.csv has, for the language setting. */
  readonly choices = signal<LanguageChoice[]>([]);

  /** Loads the texts of a language and shows them: the first time before the window starts, then on a change. */
  async use(code: string): Promise<void> {
    const answer = await this.server.get<TextsAnswer>(`/api/texts?lang=${encodeURIComponent(code)}`);
    this.texts.set(answer.texts);
    this.choices.set(answer.languages);
    this.code.set(answer.lang);
  }

  /** The user picked a language: it is shown at once and kept in the settings file. */
  async choose(code: string): Promise<void> {
    await this.use(code);
    await this.settings.set('lang', code);
    this.tellServer();
  }

  /** The server keeps the language for those that cannot ask the page: the browser extension, the window's dialogs. */
  tellServer(): void {
    this.server.post('/api/lang', { lang: this.code() }).catch(() => undefined);
  }

  /** The text of a key with its {placeholders} filled in; the key itself when texts.csv has no such row. */
  text(key: string, values?: Record<string, string | number>): string {
    return fillIn(this.texts()[key] ?? key, values);
  }
}
