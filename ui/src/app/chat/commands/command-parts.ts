/** A typed command cut into its name and the words after it: "/effort high" -> { name: 'effort', args: 'high' }. */
export function commandParts(text: string): { name: string; args: string } | null {
  const found = String(text ?? '').match(/^\/([\w-]+)\s*([\s\S]*)$/);
  return found ? { name: found[1], args: found[2].trim() } : null;
}
