import { parentFolder, pathParts, samePath } from './path-parts';

describe('pathParts', () => {
  it('splits a Windows path', () => {
    expect(pathParts('C:\\work\\app')).toEqual([
      { name: 'C:\\', path: 'C:\\' },
      { name: 'work', path: 'C:\\work' },
      { name: 'app', path: 'C:\\work\\app' },
    ]);
  });

  it('splits a POSIX path', () => {
    expect(pathParts('/home/me')).toEqual([
      { name: '/', path: '/' },
      { name: 'home', path: '/home' },
      { name: 'me', path: '/home/me' },
    ]);
  });

  it('finds the folder above', () => {
    expect(parentFolder('C:\\work\\app')).toBe('C:\\work');
    expect(parentFolder('C:\\work')).toBe('C:\\');
    expect(parentFolder('/home')).toBe('/');
    expect(parentFolder('/')).toBe('');
  });

  it('compares paths', () => {
    expect(samePath('C:\\Work\\', 'c:\\work')).toBe(true);
    expect(samePath('/a', '/b')).toBe(false);
  });
});
