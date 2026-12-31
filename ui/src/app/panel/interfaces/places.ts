/** A drive or a mounted disk; free and total are null when it was not asked (a network drive). */
export interface Drive {
  path: string;
  label: string;
  free: number | null;
  total: number | null;
}

/** What GET /api/places answers: the drives, and the user's own folders (key: home, desktop, documents, downloads). */
export interface Places {
  drives: Drive[];
  folders: { key: string; path: string }[];
}
