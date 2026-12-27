// Folder paths as the window compares and shows them. Windows paths are not case sensitive, and a path may come
// with or without its last slash, so two paths are compared by these rules, never with ===.

/** The same folder: case and a last slash do not matter. */
export function sameFolder(a: string | null | undefined, b: string | null | undefined): boolean {
  return withoutLastSlash(a).toLowerCase() === withoutLastSlash(b).toLowerCase();
}

/** The folder a path is in: "C:\\work\\app" -> "C:\\work". */
export function parentFolder(path: string | null | undefined): string {
  return withoutLastSlash(path).replace(/[\\/][^\\/]*$/, '');
}

/** The last name of a path: "C:\\work\\app\\" -> "app". */
export function lastName(path: string | null | undefined): string {
  return withoutLastSlash(path).split(/[\\/]/).pop() || String(path ?? '');
}

/** The key a folder is kept under (in the settings file): its path in small letters. */
export function folderKey(path: string): string {
  return withoutLastSlash(path).toLowerCase();
}

function withoutLastSlash(path: string | null | undefined): string {
  return String(path ?? '').replace(/[\\/]+$/, '');
}
