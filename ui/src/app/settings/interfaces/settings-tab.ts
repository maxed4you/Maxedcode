/** A tab of a settings section: its name (already in the user's language) and how many things it lists. */
export interface SettingsTab {
  key: string;
  label: string;
  count?: number;
  /** A small light before the name: something runs, is off, or is missing. */
  light?: 'ok' | 'off' | 'none';
  /** What the light means, as a tooltip. */
  title?: string;
}
