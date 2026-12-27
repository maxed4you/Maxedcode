/** When a file changed, shortly: the time for today, else the day ("12 Mar", "12 Mar 2025" for another year). */
export function fileTime(seconds: number, languageCode: string, now = new Date()): string {
  if (!seconds) return '';
  const date = new Date(seconds * 1000);
  const locale = languageCode === 'ru' ? 'ru-RU' : 'en-GB';
  if (date.toDateString() === now.toDateString()) {
    return date.toLocaleTimeString(locale, { hour: '2-digit', minute: '2-digit' });
  }
  const year = date.getFullYear() === now.getFullYear() ? undefined : 'numeric';
  return date.toLocaleDateString(locale, { day: 'numeric', month: 'short', year });
}
