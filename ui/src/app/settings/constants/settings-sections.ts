import { SettingsPart } from '../interfaces/settings-part';

/** The settings' sections in their parts, in the order of the list on the left and of the map. */
export const SETTINGS_PARTS: SettingsPart[] = [
  {
    textKey: 'setPartApp',
    sections: [
      { key: 'general', icon: 'window', textKey: 'general', aboutKey: 'about.general' },
      { key: 'chat', icon: 'chat', textKey: 'secChat', aboutKey: 'about.chat' },
    ],
  },
  {
    textKey: 'setPartModel',
    sections: [
      { key: 'conn', icon: 'plug', textKey: 'connTab', aboutKey: 'about.conn' },
      { key: 'launch', icon: 'play', textKey: 'runWindow', aboutKey: 'about.launch' },
      { key: 'answers', icon: 'gauge', textKey: 'answers', aboutKey: 'about.answers' },
      { key: 'cloud', icon: 'cloud', textKey: 'cloudTab', aboutKey: 'about.cloud' },
    ],
  },
  {
    textKey: 'setPartAgent',
    sections: [
      { key: 'cli', icon: 'blocks', textKey: 'secTools', aboutKey: 'about.cli' },
      { key: 'mcp', icon: 'nodes', textKey: 'secMcp', aboutKey: 'about.mcp' },
      { key: 'hooks', icon: 'bolt', textKey: 'secHooks', aboutKey: 'about.hooks' },
      { key: 'perms', icon: 'shield', textKey: 'secPerms', aboutKey: 'about.perms' },
      { key: 'memory', icon: 'book', textKey: 'secMemory', aboutKey: 'about.memory' },
    ],
  },
  {
    textKey: 'setPartMore',
    sections: [
      { key: 'voice', icon: 'mic', textKey: 'voiceTab', aboutKey: 'about.voice' },
      { key: 'browser', icon: 'globe', textKey: 'brHead', aboutKey: 'about.browser' },
    ],
  },
];
