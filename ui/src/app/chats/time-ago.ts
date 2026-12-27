import { Language } from '../language/language';

/** "now", "5 min", "3 h", "2 d": how long ago a moment was (seconds since 1970), in the user's language. */
export function timeAgo(seconds: number, language: Language, now = Date.now() / 1000): string {
  const past = now - seconds;
  if (past < 60) return language.text('justNow');
  if (past < 3600) return Math.floor(past / 60) + language.text('min');
  if (past < 86400) return Math.floor(past / 3600) + language.text('hourShort');
  return Math.floor(past / 86400) + language.text('dayShort');
}
