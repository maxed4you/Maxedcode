import { Language } from '../../language/language';

/** A helper's line ("step 3 · browser click → thinking") in the user's language. */
export function helperLineText(line: string, language: Language): string {
  return String(line ?? '')
    .replace(/^step (\d+)/, (_, n: string) => language.text('helperStepN', { n }))
    .replace(/→ thinking$/, '→ ' + language.text('helperThinking'));
}
