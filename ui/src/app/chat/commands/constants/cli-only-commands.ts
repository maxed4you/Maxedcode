import { WindowCommand } from '../interfaces/window-command';

/** The terminal's commands that are buttons or settings in the window: /help names them and where they are. */
export const CLI_ONLY_COMMANDS: WindowCommand[] = [
  { name: 'model', textKey: 'helpModel' },
  { name: 'server', textKey: 'helpServer' },
  { name: 'cloud', textKey: 'helpCloud' },
  { name: 'effort', textKey: 'helpEffort' },
  { name: 'sampling', textKey: 'helpSampling' },
  { name: 'memory', textKey: 'helpMemory' },
  { name: 'permissions', textKey: 'helpPerms' },
  { name: 'mcp', textKey: 'helpMcp' },
  { name: 'skill', textKey: 'helpSkill' },
  { name: 'voice', textKey: 'helpVoice' },
  { name: 'computer', textKey: 'helpComputer' },
  { name: 'history', textKey: 'helpHistory' },
  { name: 'rewind', textKey: 'helpRewind' },
  { name: 'copy', textKey: 'helpCopy' },
];
