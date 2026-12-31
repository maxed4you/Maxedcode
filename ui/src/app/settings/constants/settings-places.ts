import { SettingsPlace } from '../interfaces/settings-place';

/** What the settings' search looks through: every row by the texts.csv key of its name. A new row is added here too. */
export const SETTINGS_PLACES: SettingsPlace[] = [
  { section: 'general', rows: ['theme', 'fontSize', 'language', 'permission', 'sharedFolder', 'webSearch', 'updVersion', 'updAuto'] },
  { section: 'chat', rows: ['details', 'fold', 'replies', 'traceToggle', 'busySend', 'shortcuts'] },
  { section: 'conn', tab: 'here', tabKey: 'foundHead', rows: ['foundHead'] },
  { section: 'conn', tab: 'address', tabKey: 'addrTab', rows: ['addrTab', 'recentServers'] },
  { section: 'conn', tab: 'cloud', tabKey: 'cloudHead', rows: ['cloudProvider', 'apiKey'] },
  { section: 'launch', rows: ['runModel', 'runCtx', 'runThink', 'runMtp', 'findPrograms', 'engAdd'] },
  { section: 'answers', rows: ['effortDefault', 'temperature', 'top_p', 'top_k', 'min_p'] },
  { section: 'cloud', rows: ['cloudOn', 'addProvider', 'cloudSub', 'cloudAutoSend', 'cloudTokens', 'cloudNotes'] },
  { section: 'cli', tab: 'skills', rows: ['skillsHead'] },
  { section: 'cli', tab: 'commands', rows: ['commandsHead'] },
  { section: 'cli', tab: 'agents', rows: ['agentsHead'] },
  { section: 'cli', tab: 'outside', rows: ['outsideAgents', 'othersOn'] },
  { section: 'cli', tab: 'tools', rows: ['toolsHead'] },
  { section: 'mcp', rows: ['mcpHead'] },
  { section: 'hooks', rows: ['hooksHead'] },
  { section: 'perms', rows: ['rule_allow', 'rule_ask', 'rule_deny'] },
  { section: 'memory', rows: ['memory', 'memHead'] },
  { section: 'voice', rows: ['voiceEnable'] },
  { section: 'voice', tab: 'jarvis', tabKey: 'voice.tabJarvis', rows: ['voice.service', 'voice.auto', 'voice.wake', 'voice.word', 'voice.hotkey', 'voice.orb'] },
  { section: 'voice', tab: 'hear', tabKey: 'voice.tabHear', rows: ['voice.lang', 'voice.recognizer', 'voice.listen', 'voice.owner', 'voice.mic'] },
  { section: 'voice', tab: 'speak', tabKey: 'voice.tabSpeak', rows: ['voice.speak', 'voice.speech', 'voice.voice', 'voice.speed', 'voice.barge', 'voice.speaker', 'voice.sounds'] },
  { section: 'voice', tab: 'work', tabKey: 'voice.tabWork', rows: ['voice.side', 'voice.progress'] },
  { section: 'voice', tab: 'rights', tabKey: 'voice.tabRights', rows: ['voice.mode', 'voice.computer', 'voice.early'] },
  { section: 'browser', rows: ['brToggle'] },
];
