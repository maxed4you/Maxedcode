/** A file or folder of a folder, as GET /api/ls lists it. */
export interface FileItem {
  name: string;
  path: string;
  dir: boolean;
  size: number;
  /** When it last changed, seconds since 1970. */
  mtime: number;
}
