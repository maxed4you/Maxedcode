import { readShortcuts } from './read-shortcuts';

describe('readShortcuts', () => {
  it('reads the English text', () => {
    expect(readShortcuts('Ctrl+Alt+N new session · Ctrl+Alt+, or Ctrl+/ settings · Ctrl+= / Ctrl+- font · Esc Esc stop')).toEqual([
      { keys: 'Ctrl+Alt+N', what: 'New session' },
      { keys: 'Ctrl+Alt+, or Ctrl+/', what: 'Settings' },
      { keys: 'Ctrl+= / Ctrl+-', what: 'Font' },
      { keys: 'Esc Esc', what: 'Stop' },
    ]);
  });

  it('reads the Russian text, with its dashes', () => {
    expect(readShortcuts('Ctrl+Alt+, или Ctrl+/ — настройки · Ctrl+` — терминал · Esc Esc — остановить')).toEqual([
      { keys: 'Ctrl+Alt+, или Ctrl+/', what: 'Настройки' },
      { keys: 'Ctrl+`', what: 'Терминал' },
      { keys: 'Esc Esc', what: 'Остановить' },
    ]);
  });
});
