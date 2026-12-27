import { DiffLine } from '../../chat/answer/interfaces/diff-line';

/** A file the chat's edits changed, with every edit's lines and how many lines were added and removed. */
export interface ChangedFileEdits {
  path: string;
  edits: DiffLine[][];
  added: number;
  removed: number;
}
