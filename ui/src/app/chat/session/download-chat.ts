import { ChatSession } from './chat-session';
import { chatMarkdown } from './chat-markdown';

/** Saves a chat as a Markdown file through the browser's download (the chat's title is the file's name). */
export function downloadChat(session: ChatSession, youHeading: string): void {
  const text = chatMarkdown(session.title(), session.items, youHeading);
  const link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob([text], { type: 'text/markdown' }));
  link.download = (session.title() || 'chat').replace(/[\\/:*?"<>|]+/g, '_').slice(0, 60) + '.md';
  link.click();
  URL.revokeObjectURL(link.href);
}
