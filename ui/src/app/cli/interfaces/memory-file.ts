/** A memory file the agent reads for a folder (CLAUDE.md, MEMORY.md ...): where it is and how long. */
export interface MemoryFile {
  label: string;
  path: string;
  lines: number;
}
