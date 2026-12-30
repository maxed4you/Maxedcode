/** One shortcut: its keys and what they do. */
interface Shortcut {
  keys: string;
  what: string;
}

/** The text of all shortcuts ("Ctrl+Alt+N new session · Esc Esc — stop") as a list, for one row each. */
export function readShortcuts(text: string): Shortcut[] {
  return text
    .split(' · ')
    .map((part) => part.match(/^((?:(?:Ctrl|Alt|Shift|Cmd|⌘|⌥|⇧)\S*|Esc|or|или|\/)(?:\s(?:(?:Ctrl|Alt|Shift|Cmd)\+\S*|Esc|or|или|\/)(?=\s))*)\s+(?:—\s+)?(.+)$/))
    .filter((found) => !!found)
    .map(([, keys, what]) => ({ keys, what: what.charAt(0).toUpperCase() + what.slice(1) }));
}
