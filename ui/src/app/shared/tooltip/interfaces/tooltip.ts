/** A tooltip shown: its text and where (the middle of its element, under or over it). */
export interface Tooltip {
  text: string;
  x: number;
  y: number;
  above: boolean;
}
