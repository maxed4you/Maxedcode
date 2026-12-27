/** A piece of highlighted code. kind: '' plain, k keyword, s string, c comment, n number, v variable, f call. */
export interface CodePiece {
  text: string;
  kind: '' | 'k' | 's' | 'c' | 'n' | 'v' | 'f';
}
