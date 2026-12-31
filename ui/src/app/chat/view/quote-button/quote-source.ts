/**
 * Where a selected text is from: an element with data-quote="<path>" (the panel's file preview) names it, and in a
 * source text its lines too ("C:\\work\\a.py:3-7"). '' for text of the chat itself.
 */
export function quoteSource(selection: Range): string {
  const start = selection.startContainer;
  const place = (start instanceof Element ? start : start.parentElement)?.closest<HTMLElement>('[data-quote]');
  if (!place) return '';
  const path = place.dataset['quote'] ?? '';
  if (place.tagName !== 'PRE') return path;
  const before = document.createRange();
  before.selectNodeContents(place);
  before.setEnd(selection.startContainer, selection.startOffset);
  const first = before.toString().split('\n').length;
  const last = first + selection.toString().replace(/\n+$/, '').split('\n').length - 1;
  return `${path}:${first}${last > first ? '-' + last : ''}`;
}
