import { SavedMessage } from './interfaces/saved-message';

/** A chat as a Markdown file: its title, then each message the user sent and each answer's text. */
export function chatMarkdown(title: string, items: SavedMessage[], youHeading: string): string {
  const lines = ['# ' + (title || 'maxedcode'), ''];
  for (const message of items) {
    if (message.role === 'user') lines.push('## ' + youHeading, '', message.text ?? '', '');
    else if (message.role === 'assistant' && message.text) lines.push('## maxedcode', '', message.text, '');
  }
  return lines.join('\n');
}
