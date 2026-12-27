/** An own way being added or edited: the program it belongs to, its command, name and address. */
export interface WayDraft {
  kind: string;
  id?: string;
  name: string;
  command: string;
  base: string;
}
