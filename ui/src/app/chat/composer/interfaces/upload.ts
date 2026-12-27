/** A file being uploaded into the chat (pasted, dropped, or a picture picked in the page). */
export interface Upload {
  /** The file's bytes, kept to try again after a failure. */
  file: File;
  name: string;
  size: number;
  /** A picture's address in the page, shown before it is on the disk. */
  previewUrl: string;
  /** How much is sent, 0 to 100. */
  progress: number;
  /** Why it failed; '' while it goes. */
  error: string;
}
