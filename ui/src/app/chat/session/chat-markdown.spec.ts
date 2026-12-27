import { chatMarkdown } from './chat-markdown';

describe('chatMarkdown', () => {
  it('keeps what was said and leaves out steps without text and tool results', () => {
    const text = chatMarkdown(
      'Bug hunt',
      [
        { role: 'user', text: 'Find it' },
        { role: 'assistant', text: '', calls: [{ id: 'a', name: 'grep', args: {} }] },
        { role: 'tool', id: 'a', content: 'x.py:1' },
        { role: 'assistant', text: 'Found in x.py.' },
      ],
      'You',
    );
    expect(text).toBe('# Bug hunt\n\n## You\n\nFind it\n\n## maxedcode\n\nFound in x.py.\n');
  });

  it('a chat without a title is called maxedcode', () => {
    expect(chatMarkdown('', [], 'You')).toBe('# maxedcode\n');
  });
});
