import { SnippetPart } from './interfaces/snippet-part';

/** A search snippet ("…the ‹words› found…") cut into plain and found pieces. */
export function markedParts(snippet: string): SnippetPart[] {
  const parts: SnippetPart[] = [];
  for (const piece of String(snippet ?? '').split('\u203a')) {
    const [before, found] = piece.split('\u2039');
    if (before) parts.push({ text: before, marked: false });
    if (found) parts.push({ text: found, marked: true });
  }
  return parts;
}
