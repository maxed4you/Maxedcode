/** A file or folder named in a message for the agent to read: "@path ", in quotes when the path has spaces. */
export function mention(path: string): string {
  return '@' + (/\s/.test(path) ? `"${path}"` : path) + ' ';
}
