/** What GET /api/mtime answers about a path: mtime null when there is nothing there. */
export interface PathInfo {
  mtime: number | null;
  dir?: boolean;
}
