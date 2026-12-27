import { splitCommand } from './split-command';

describe('splitCommand', () => {
  it('cuts the command off a title', () => {
    expect(splitCommand('Permissions: /permissions, /allow')).toEqual({ name: 'Permissions', command: '/permissions, /allow' });
    expect(splitCommand('Память — /memory')).toEqual({ name: 'Память', command: '/memory' });
  });

  it('a title without a command stays whole', () => {
    expect(splitCommand('General')).toEqual({ name: 'General', command: '' });
    expect(splitCommand('Time: 10:30')).toEqual({ name: 'Time: 10:30', command: '' });
  });
});
