import { SettingsSection } from './settings-section';

/** Sections that belong together ("Model"): the heading's texts.csv key and the sections. */
export interface SettingsPart {
  textKey: string;
  sections: SettingsSection[];
}
