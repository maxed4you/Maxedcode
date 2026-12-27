/** One line of a diff: ' ' the same, '+' added, '-' removed, '@' a gap between parts. */
export type DiffLine = [' ' | '+' | '-' | '@', string];
