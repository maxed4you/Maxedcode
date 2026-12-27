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
  await language.use(settings.get('lang', DEFAULT_LANGUAGE));
  language.tellServer();
}

export const appConfig: ApplicationConfig = {
  providers: [provideBrowserGlobalErrorListeners(), provideAppInitializer(loadSettingsAndTexts)],
};
