/** What a tab of the side panel shows. */
export type PanelTabKind = 'files' | 'file' | 'terminal' | 'browser' | 'changes';

/** A tab of the side panel (the start page is not one: it shows when no tab is chosen). */
export interface PanelTab {
  id: string;
  kind: PanelTabKind;
  /** Its name on the tab: a text already in the user's language, or a file or page name. */
  label: string;
  /** files / file: the path; browser: the address it opened with; terminal: the folder it starts in. */
  target: string;
  /** file: opened by a click in the explorer: the next file clicked there takes its place (a double click keeps it). */
  passing?: boolean;
  /** terminal: a command typed into it once it starts. */
  command?: string;
  /** terminal: the server's terminal it shows (one that survived a reload of the page). */
  terminalId?: string;
}
