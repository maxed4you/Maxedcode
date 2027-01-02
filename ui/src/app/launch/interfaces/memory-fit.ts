/** The memory a model takes and what this PC has, in GB (agent/maxedcode/models/fit.py, look). */
export interface MemoryFit {
  weights: number;
  /** At most, for the whole context; null: the file does not say. */
  context: number | null;
  graphics: number | null;
  memory: number | null;
  /** The two above are what is free now; else all there is, because what runs is closed first. */
  free: boolean;
  /** On the graphics card alone, partly in the main memory, more than both; '' = not known. */
  where: 'gpu' | 'split' | 'disk' | '';
}
