import { Pipe, PipeTransform } from '@angular/core';

/** A piece of a search snippet: found words are marked. */
export interface SnippetPart {
  text: string;
  marked: boolean;
}

/**
 * A snippet of GET /api/search ("…the ‹words› found…") cut into pieces, so the template marks the found words
 * with <mark> and never puts the chat's text into the page as HTML:
 * @for (part of snippet | markedParts; track $index) { ... }
 */
@Pipe({ name: 'markedParts' })
export class MarkedPartsPipe implements PipeTransform {
  transform(snippet: string): SnippetPart[] {
    return markedParts(snippet);
  }
}

export function markedParts(snippet: string): SnippetPart[] {
  const parts: SnippetPart[] = [];
  for (const piece of String(snippet ?? '').split('\u203a')) {
    const [before, found] = piece.split('\u2039');
    if (before) parts.push({ text: before, marked: false });
    if (found) parts.push({ text: found, marked: true });
  }
  return parts;
}
