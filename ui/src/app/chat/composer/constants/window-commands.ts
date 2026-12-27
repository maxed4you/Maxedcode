import { WindowCommand } from '../interfaces/window-command';

/** The commands of the "/" menu and of /help. */
export const WINDOW_COMMANDS: WindowCommand[] = [
  { name: 'local', textKey: 'cmdLocal' },
  { name: 'settings', textKey: 'cmdSettings' },
  { name: 'btw', textKey: 'cmdBtw' },
  { name: 'undo', textKey: 'cmdUndo' },
  { name: 'compact', textKey: 'cmdCompact' },
  { name: 'context', textKey: 'cmdContext' },
  { name: 'run', textKey: 'cmdRun', onlyWhenTyped: true },
  { name: 'redo', textKey: 'cmdRedo', onlyWhenTyped: true },
  { name: 'cache', textKey: 'cmdCache', onlyWhenTyped: true },
  { name: 'init', textKey: 'cmdInit', onlyWhenTyped: true },
  { name: 'help', textKey: 'cmdHelp', onlyWhenTyped: true },
  { name: 'plan', textKey: 'cmdPlan', onlyWhenTyped: true },
  { name: 'auto', textKey: 'cmdAuto', onlyWhenTyped: true },
  { name: 'manual', textKey: 'cmdManual', onlyWhenTyped: true },
  { name: 'export', textKey: 'cmdExport', onlyWhenTyped: true },
  { name: 'new', textKey: 'cmdNew', onlyWhenTyped: true },
];
