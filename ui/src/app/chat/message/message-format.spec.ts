import { fileLine, fileOfLine, joinMessage, splitMessage } from './message-format';

describe('message parts', () => {
  it('puts quotes first and each file on a line of its own', () => {
    const message = joinMessage('Fix this', ['line one\nline two'], [
      { path: 'C:\\shots\\a.png', name: 'a.png' },
      { path: 'C:\\my code\\b.py', name: 'b.py' },
      { path: 'C:\\code\\c.py', name: 'c.py' },
    ]);
    expect(message).toBe('> line one\n> line two\n\nFix this\n"C:\\shots\\a.png"\n@"C:\\my code\\b.py"\n@C:\\code\\c.py');
  });

  it('a command stays first, before the quotes', () => {
    expect(joinMessage('/btw why', ['x'], [])).toBe('/btw > x\n\nwhy');
  });

  it('cuts a message back into the same parts', () => {
    const parts = splitMessage('> q1\n\n> q2\n\nhello\n"C:\\a.png"\n@C:\\b.py');
    expect(parts.quotes).toEqual(['q1', 'q2']);
    expect(parts.text).toBe('hello');
    expect(parts.files.map((f) => f.name)).toEqual(['a.png', 'b.py']);
  });

  it('keeps an uploaded file with its size and hash', () => {
    const file = { path: 'C:\\up\\report.pdf', name: 'report.pdf', size: 1200, sha: 'abcdef0123456789' };
    expect(fileOfLine(fileLine(file))).toEqual({ ...file, sha: 'abcdef01' });
  });

  it('gives back what it was given, again and again', () => {
    const files = [
      { path: 'C:\\my pics\\a b.png', name: 'a b.png' },
      { path: 'C:\\x\\notes.md', name: 'notes.md' },
      { path: 'C:\\x\\one, two.txt', name: 'one, two.txt' },
    ];
    const message = joinMessage('look\nhere', ['said\nbefore'], files);
    const parts = splitMessage(message);
    expect(parts.text).toBe('look\nhere');
    expect(parts.quotes).toEqual(['said\nbefore']);
    expect(parts.files.map((file) => [file.path, file.name])).toEqual(files.map((file) => [file.path, file.name]));
    expect(joinMessage(parts.text, parts.quotes, parts.files)).toBe(message);
  });

  it('leaves alone what the user wrote', () => {
    for (const text of ['see "a.png" and @here', '@someone', '"quoted words"', 'open "C:\\x\\a.png" please']) {
      const parts = splitMessage(text);
      expect([parts.text, parts.files]).toEqual([text, []]);
    }
  });

  it('does not take a path in a code block or a relative path for a file', () => {
    expect(splitMessage('```\n@C:\\x.py\n```').files).toEqual([]);
    expect(fileOfLine('@src/x.py')).toBeNull();
    expect(fileOfLine('"C:\\notes.txt"')).toBeNull(); // quoted without @: only pictures
  });
});
