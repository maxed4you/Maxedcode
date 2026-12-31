import { FileItem } from './interfaces/file-item';
import { FileSort } from './interfaces/file-sort';

/** The rows in the order asked for, folders first; the server lists them by name already. */
export function sortFiles(items: FileItem[], sort: FileSort): FileItem[] {
  if (sort === 'name') return items;
  const value = (item: FileItem) => (sort === 'time' ? item.mtime : item.size);
  return [...items].sort((one, other) => Number(other.dir) - Number(one.dir) || value(other) - value(one));
}
