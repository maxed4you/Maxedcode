/** The system's language when nothing is picked yet: Russian for a Russian system, English for any other. */
export function systemLanguage(): string {
  return /^ru\b/i.test(navigator.language || '') ? 'ru' : 'en';
}
