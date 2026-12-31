/** The keys the voice can register system-wide besides letters and digits (agent/maxedcode/voice/service.py). */
const NAMED: Record<string, string> = { Space: 'space', Tab: 'tab', Home: 'home', End: 'end', Insert: 'insert', Pause: 'pause' };

/** The modifiers held in a key event, in the order people write them. */
export function heldKeys(event: Pick<KeyboardEvent, 'ctrlKey' | 'altKey' | 'shiftKey' | 'metaKey'>): string[] {
  return [event.ctrlKey && 'ctrl', event.altKey && 'alt', event.shiftKey && 'shift', event.metaKey && 'win'].filter((key) => !!key) as string[];
}

/**
 * A key event as a combination ("ctrl+alt+space"), or '' while it is none yet: a modifier alone, a key without one, a key
 * that cannot be registered. By the key's place (event.code), so it is the same in any keyboard layout.
 */
export function readHotkey(event: Pick<KeyboardEvent, 'code' | 'ctrlKey' | 'altKey' | 'shiftKey' | 'metaKey'>): string {
  const held = heldKeys(event);
  const key = NAMED[event.code] ?? event.code.match(/^(?:Key([A-Z])|Digit(\d)|(F(?:[1-9]|1[0-2])))$/)?.slice(1).find((part) => !!part)?.toLowerCase();
  return held.length && key ? [...held, key].join('+') : '';
}

/** "ctrl+alt+space" -> "Ctrl + Alt + Space". */
export function showHotkey(keys: string): string {
  return keys
    .split('+')
    .filter((key) => !!key.trim())
    .map((key) => key.trim().charAt(0).toUpperCase() + key.trim().slice(1))
    .join(' + ');
}
