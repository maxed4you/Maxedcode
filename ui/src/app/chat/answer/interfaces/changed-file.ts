/** A file a turn's edits changed, with how many lines they added and removed. */
export interface ChangedFile {
  path: string;
  added: number;
  removed: number;
}
