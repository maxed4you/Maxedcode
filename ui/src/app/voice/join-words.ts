/** Words added after a text: with a space between them unless the text ends in one (or is empty). */
export function joinWords(text: string, words: string): string {
  return text + (text && !/\s$/.test(text) ? ' ' : '') + words;
}
