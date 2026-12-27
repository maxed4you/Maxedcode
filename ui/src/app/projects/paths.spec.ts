import { folderKey, lastName, parentFolder, sameFolder } from './paths';

describe('paths', () => {
  it('compares folders without case and last slash', () => {
    expect(sameFolder('C:\\Work\\App', 'c:\\work\\app\\')).toBe(true);
    expect(sameFolder('/home/u/a', '/home/u/a/')).toBe(true);
    expect(sameFolder('C:\\work\\app', 'C:\\work\\apps')).toBe(false);
    expect(sameFolder('', null)).toBe(true);
  });

  it('finds the parent folder and the last name', () => {
    expect(parentFolder('C:\\work\\app\\')).toBe('C:\\work');
    expect(parentFolder('/home/u/a')).toBe('/home/u');
    expect(lastName('C:\\work\\app\\')).toBe('app');
    expect(lastName('/home/u/a')).toBe('a');
  });

  it('keeps a folder under its path in small letters', () => {
    expect(folderKey('C:\\Work\\App\\')).toBe('c:\\work\\app');
  });
});
