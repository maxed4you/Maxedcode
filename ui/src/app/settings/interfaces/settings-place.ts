/** Rows of the settings the search finds: where they are and the texts.csv keys of their names. */
export interface SettingsPlace {
  section: string;
  /** The section's tab they are on, and the key of its name. */
  tab?: string;
  tabKey?: string;
  rows: string[];
}
