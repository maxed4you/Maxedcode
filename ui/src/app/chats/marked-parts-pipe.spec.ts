import { markedParts } from './marked-parts-pipe';

describe('markedParts', () => {
  it('cuts a snippet into plain and found pieces', () => {
    expect(markedParts('… the \u2039words\u203a found \u2039here\u203a')).toEqual([
      { text: '… the ', marked: false },
      { text: 'words', marked: true },
      { text: ' found ', marked: false },
      { text: 'here', marked: true },
    ]);
  });

  it('keeps a snippet without marks as it is', () => {
    expect(markedParts('plain <b>text</b>')).toEqual([{ text: 'plain <b>text</b>', marked: false }]);
    expect(markedParts('')).toEqual([]);
  });
});
