/** A file for the preview, as GET /api/file answers. */
export interface FileAnswer {
  path?: string;
  text?: string;
  /** Not text (the preview shows an image, or only its size). */
  binary?: boolean;
  size?: number;
  /** Only its start is shown: the file is bigger. */
  cut?: boolean;
  mtime?: number;
  error?: string;
}
