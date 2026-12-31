import { FileItem } from './interfaces/file-item';
import { sortFiles } from './sort-files';

const item = (name: string, dir: boolean, size: number, mtime: number): FileItem => ({ name, path: name, dir, size, mtime });

describe('sortFiles', () => {
  const items = [item('a', true, 0, 1), item('b', true, 0, 9), item('c', false, 5, 2), item('d', false, 7, 1)];
  const names = (sort: 'name' | 'time' | 'size') => sortFiles(items, sort).map((one) => one.name).join('');

  it('keeps folders first in every order', () => {
    expect(names('name')).toBe('abcd');
    expect(names('time')).toBe('bacd');
    expect(names('size')).toBe('abdc');
  });
});
