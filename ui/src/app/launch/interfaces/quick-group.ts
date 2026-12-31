import { QuickRow } from './quick-row';

/** A program in the small start window, with all it can start. */
export interface QuickGroup {
  kind: string;
  label: string;
  rows: QuickRow[];
}
