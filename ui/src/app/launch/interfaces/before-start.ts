import { MemoryFit } from './memory-fit';

/** What a start would meet (agent/maxedcode/models/launch.py, before_start). */
export interface BeforeStart {
  /** The model servers that hold a model now. */
  running: {
    kind: string;
    label: string;
    model: string;
    ctx?: number | null;
    base: string;
    /** Started from maxedcode, not by hand. */
    by_app: boolean;
    /** The start closes it by itself. */
    ends: boolean;
  }[];
  /** They can stay while the new one runs. */
  beside: boolean;
  /** The memory the model takes; none when it is not a file whose size is known. */
  fit?: MemoryFit | null;
}
