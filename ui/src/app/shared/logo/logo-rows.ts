import { LOGO_GLYPHS } from './constants/logo-glyphs';
import { LogoPiece } from './interfaces/logo-piece';

/** The rows of a word in the block logo, each cut into runs of letter and fill ("░" is drawn as a dark "█"). */
export function logoRows(word: string): LogoPiece[][] {
  return [0, 1, 2, 3].map((row) => {
    const line = [...word].map((letter) => LOGO_GLYPHS[letter][row]).join(' ');
    const pieces: LogoPiece[] = [];
    for (const character of line) {
      const fill = character === '░';
      const last = pieces[pieces.length - 1];
      if (last && last.fill === fill) last.text += fill ? '█' : character;
      else pieces.push({ text: fill ? '█' : character, fill });
    }
    return pieces;
  });
}
