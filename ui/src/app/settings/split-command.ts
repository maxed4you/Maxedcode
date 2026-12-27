/**
 * A settings title that names the terminal command doing the same ("Permissions: /permissions, /allow") cut into
 * its name and the command, which the window shows as a tag.
 */
export function splitCommand(title: string): { name: string; command: string } {
  const found = String(title ?? '').match(/^(.*?)\s*(?:—|:)\s*(\/.*)$/);
  return found ? { name: found[1], command: found[2] } : { name: String(title ?? ''), command: '' };
}
