import { Pipe, PipeTransform } from '@angular/core';
import { SnippetPart } from './interfaces/snippet-part';
import { markedParts } from './marked-parts';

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
