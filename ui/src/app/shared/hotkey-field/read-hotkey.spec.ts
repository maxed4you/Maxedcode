import { heldKeys, readHotkey, showHotkey } from './read-hotkey';

const press = (code: string, ...held: string[]) => ({
  code,
  ctrlKey: held.includes('ctrl'),
  altKey: held.includes('alt'),
  shiftKey: held.includes('shift'),
  metaKey: held.includes('win'),
});

describe('readHotkey', () => {
  it('reads letters, digits, F keys and the named ones by their place', () => {
    expect(readHotkey(press('Space', 'ctrl', 'alt'))).toBe('ctrl+alt+space');
    expect(readHotkey(press('KeyJ', 'win', 'shift'))).toBe('shift+win+j');
    expect(readHotkey(press('Digit1', 'alt'))).toBe('alt+1');
    expect(readHotkey(press('F12', 'ctrl'))).toBe('ctrl+f12');
  });

  it('is nothing yet while only modifiers are held, without one, or for a key that cannot be registered', () => {
    expect(readHotkey(press('ControlLeft', 'ctrl'))).toBe('');
    expect(readHotkey(press('KeyJ'))).toBe('');
    expect(readHotkey(press('ArrowUp', 'ctrl'))).toBe('');
  });

  it('shows it as people write it', () => {
    expect(heldKeys(press('KeyA', 'shift', 'ctrl'))).toEqual(['ctrl', 'shift']);
    expect(showHotkey('ctrl+alt+space')).toBe('Ctrl + Alt + Space');
    expect(showHotkey('')).toBe('');
  });
});
