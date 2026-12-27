import { shortDescription } from './short-description';

describe('shortDescription', () => {
  it('drops the words for the model and keeps the first sentence', () => {
    expect(shortDescription('Use when the user asks to review code. Looks at the diff.')).toBe('Review code');
  });

  it('a task kind: what follows "a task involves"', () => {
    expect(shortDescription('Use when a task involves .pdf, .docx or .xlsx files; reads them')).toBe('.pdf, .docx or .xlsx files');
  });

  it('a plain description stays, up to a dash or a bracket', () => {
    expect(shortDescription('commit the staged changes - with a good message')).toBe('Commit the staged changes');
    expect(shortDescription('Deploy (needs a token)')).toBe('Deploy');
  });

  it('nothing in, nothing out', () => {
    expect(shortDescription('')).toBe('');
  });
});
