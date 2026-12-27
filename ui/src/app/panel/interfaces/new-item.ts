/** A new file ('touch') or folder ('mkdir') being named, at the top of its folder. */
export interface NewItem {
  kind: 'touch' | 'mkdir';
  folder: string;
}
