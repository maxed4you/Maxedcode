import { ApplicationConfig, inject, provideAppInitializer, provideBrowserGlobalErrorListeners } from '@angular/core';
import { Appearance } from './appearance/appearance';
import { Language } from './language/language';
import { DEFAULT_LANGUAGE } from './language/constants/default-language';
import { WindowSettings } from './window-settings/window-settings';

/** Before the window shows anything: its settings file, then the texts of its language, then its look. */
async function loadSettingsAndTexts(): Promise<void> {
  const settings = inject(WindowSettings);
  const language = inject(Language);
  inject(Appearance); // made now: from here on it keeps the theme and the font size on the page
  await settings.load();
  // until one is picked: the computer's language when there are texts in it, else English
  await language.use(settings.get('lang', navigator.language.slice(0, 2).toLowerCase()));
  if (!language.choices().some((choice) => choice.code === language.code())) await language.use(DEFAULT_LANGUAGE);
  language.tellServer();
}

export const appConfig: ApplicationConfig = {
  providers: [provideBrowserGlobalErrorListeners(), provideAppInitializer(loadSettingsAndTexts)],
};
