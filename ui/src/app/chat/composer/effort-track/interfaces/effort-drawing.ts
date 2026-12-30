/** What the effort track shows at one moment (drawEffort). */
export interface EffortDrawing {
  width: number;
  height: number;
  /** The thumb's middle, px from the left. */
  thumb: number;
  /** How many levels the model has, and which of them is the usual one (-1: none is marked). */
  levels: number;
  usual: number;
  /** The dots' colour as "r, g, b". */
  colour: string;
  /** Milliseconds: the dots twinkle with it. */
  time: number;
}
