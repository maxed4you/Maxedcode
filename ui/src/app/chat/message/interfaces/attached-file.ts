/** A file attached to a message. `sha` and `size` only for a file uploaded into the chat. */
export interface AttachedFile {
  path: string;
  name: string;
  size?: number;
  sha?: string;
}
