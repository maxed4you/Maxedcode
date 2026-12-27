/** {name} placeholders filled in: fillIn('{n} of {of}', { n: 1, of: 4 }) -> '1 of 4'. */
export function fillIn(text: string, values?: Record<string, string | number>): string {
  let filled = text;
  for (const [name, value] of Object.entries(values ?? {})) {
    filled = filled.split(`{${name}}`).join(String(value));
  }
  return filled;
}
