import { Language } from '../../language/language';

/** A file's size the way people read it: "830 B", "4.2 KB", "12 MB". */
export function sizeText(bytes: number | undefined | null, language: Language): string {
  if (bytes === undefined || bytes === null) return '';
  if (bytes < 1000) return `${bytes} ${language.text('unit.b')}`;
  const inKilobytes = bytes < 1e6;
  const amount = bytes / (inKilobytes ? 1000 : 1e6);
  const shown = amount.toFixed(amount < 10 ? 1 : 0).replace(/\.0$/, '');
  return `${shown} ${language.text(inKilobytes ? 'unit.kb' : 'unit.mb')}`;
}
