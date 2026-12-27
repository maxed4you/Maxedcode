/** A part of a path on the explorer's path bar: its name and the folder it leads to. */
export interface PathPart {
  name: string;
  path: string;
}

/** The parts of a folder's path, from its drive or root on (C:\a\b -> C:\, a, b; /home/me -> /, home, me). */
export function pathParts(folder: string): PathPart[] {
  const slash = folder.includes('\\') ? '\\' : '/';
  const names = folder.replace(/[\\/]+$/, '').split(/[\\/]/);
  const parts: PathPart[] = [];
  let path = '';
  names.forEach((name, index) => {
    if (index === 0) {
      path = name + slash;
      parts.push({ name: name ? name + slash : slash, path });
      return;
    }
    if (!name) return;
    path = (path.endsWith(slash) ? path : path + slash) + name;
    parts.push({ name, path });
  });
  return parts;
}

/** The folder a path is in ('' for a drive or the root). */
export function parentFolder(path: string): string {
  const parts = pathParts(path);
  return parts.length > 1 ? parts[parts.length - 2].path : '';
}

/** Two paths name the same place (Windows paths do not mind the case or a slash at the end). */
export function samePath(one: string, other: string): boolean {
  const plain = (path: string) => path.replace(/[\\/]+$/, '').toLowerCase();
  return plain(one) === plain(other);
}
