import { Language } from '../../language/language';

const UNITS = ['unit.b', 'unit.kb', 'unit.mb', 'unit.gb', 'unit.tb'];

/** A file's size the way people read it: "830 B", "4.2 KB", "12 MB", "1.5 TB". */
export function sizeText(bytes: number | undefined | null, language: Language): string {
  if (bytes === undefined || bytes === null) return '';
  if (bytes < 1000) return `${bytes} ${language.text('unit.b')}`;
  const unit = Math.min(Math.floor(Math.log10(bytes) / 3), UNITS.length - 1);
  const amount = bytes / 1000 ** unit;
  const shown = amount.toFixed(amount < 10 ? 1 : 0).replace(/\.0$/, '');
  return `${shown} ${language.text(UNITS[unit])}`;
}
