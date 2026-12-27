import { SettingsSection } from '../interfaces/settings-section';

/** The settings dialog's sections, in the order of its buttons; '-' is a line between groups of them. */
export const SETTINGS_SECTIONS: (SettingsSection | '-')[] = [
  { key: 'general', icon: 'gear', textKey: 'general' },
  { key: 'chat', icon: 'chat', textKey: 'secChat' },
  { key: 'conn', icon: 'server', textKey: 'connTab' },
  { key: 'launch', icon: 'play', textKey: 'runWindow' },
  { key: 'answers', icon: 'sliders', textKey: 'answers' },
  { key: 'cloud', icon: 'globe', textKey: 'cloudTab' },
  '-',
  { key: 'cli', icon: 'code', textKey: 'secTools' },
  { key: 'mcp', icon: 'link', textKey: 'secMcp' },
  { key: 'hooks', icon: 'branch', textKey: 'secHooks' },
  { key: 'perms', icon: 'shield', textKey: 'secPerms' },
  { key: 'memory', icon: 'brain', textKey: 'secMemory' },
  '-',
  { key: 'voice', icon: 'mic', textKey: 'voiceTab' },
  { key: 'browser', icon: 'compass', textKey: 'brHead' },
];
