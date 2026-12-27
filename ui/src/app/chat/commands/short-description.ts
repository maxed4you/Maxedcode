/**
 * A skill's description is written for the model ("Use when the user asks to review ..."): the "/" menu shows the
 * part a person reads ("Review ..."), up to the end of its first sentence.
 */
export function shortDescription(text: string): string {
  const rest = String(text ?? '').replace(
    /^\s*use (?:this )?when (?:the user (?:asks|wants) (?:you )?(?:to |for )?|a task involves |)/i,
    '',
  );
  const first = rest.split(/(?<=[.;])\s|\s[-–—]\s|\s\(/)[0].replace(/[.;]$/, '');
  return first ? first.charAt(0).toUpperCase() + first.slice(1) : '';
}
