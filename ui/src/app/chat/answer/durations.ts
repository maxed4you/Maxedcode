import { Language } from '../../language/language';

/** "45s", "3min 5s": how long something took, in the user's language. */
export function secondsText(milliseconds: number, language: Language): string {
  const seconds = Math.max(0, Math.round(milliseconds / 1000));
  if (seconds < 60) return seconds + language.text('sec');
  return Math.floor(seconds / 60) + language.text('min') + ' ' + (seconds % 60) + language.text('sec');
}

/** A step's time: tenths under 10 s ("2.4 s"), else as secondsText. */
export function stepTimeText(milliseconds: number, language: Language): string {
  if (milliseconds < 10_000) return (Math.max(0, milliseconds) / 1000).toFixed(1) + ' ' + language.text('sec');
  return secondsText(milliseconds, language);
}
