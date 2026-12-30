/** A tab of a settings section: its name (already in the user's language) and how many things it lists. */
export interface SettingsTab {
  key: string;
  label: string;
  count?: number;
}
