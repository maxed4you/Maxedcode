/** One step of a helper (a subagent or the browser helper) in its timeline: what it did and what it thought. */
export interface HelperStep {
  step: number;
  /** What it did in this step ("click #login", "read_file a.py"). */
  acts: string[];
  /** Its reasoning in this step. */
  think: string;
  /** The reasoning is shown in full (else folded to a few lines). */
  open: boolean;
}
