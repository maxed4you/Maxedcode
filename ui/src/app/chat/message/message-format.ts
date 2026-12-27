// How a message carries what was attached to it. The model reads the message as plain text, so each attachment
// is a line of its own after the text:
//   "C:\path\picture.png"   an image: the model gets the picture
//   @C:\path\file.py        a file: its text goes along (@"..." when the path has spaces)
//   [File "name" (...)]     a file uploaded into the chat: a note for the model where its copy is
// Text the user selected and asks about leads the message as "> " lines, one block per selection.
import { MODEL_PICTURE } from './constants/picture-files';
import { AttachedFile } from './interfaces/attached-file';
import { MessageParts } from './interfaces/message-parts';

const FULL_PATH = /^([A-Za-z]:[\\/]|\\\\|\/)/;
const UPLOADED = /^\[File "(.*)" \((\d+) bytes, sha256:(\w+)\): verbatim read-only copy saved at ("(?:[^"\\]|\\.)*")\. .*\]$/;

export function fileName(path: string): string {
  return String(path).replace(/[\\/]+$/, '').split(/[\\/]/).pop() ?? path;
}

/** The line a file becomes in a message. */
export function fileLine(file: AttachedFile): string {
  if (MODEL_PICTURE.test(file.path)) return `"${file.path}"`;
  if (file.sha) {
    return (
      `[File "${file.name}" (${file.size} bytes, sha256:${file.sha.slice(0, 8)}): verbatim read-only copy saved at ` +
      JSON.stringify(file.path) +
      '. Read that path with your file tools when its contents are needed; copy it to a writable location before modifying it.]'
    );
  }
  return /[\s,;#]/.test(file.path) ? `@"${file.path}"` : '@' + file.path;
}

/** The file a line of a message stands for, or null. */
export function fileOfLine(line: string): AttachedFile | null {
  const uploaded = line.match(UPLOADED);
  if (uploaded) {
    try {
      return { path: JSON.parse(uploaded[4]), name: uploaded[1], size: Number(uploaded[2]), sha: uploaded[3] };
    } catch {
      return null;
    }
  }
  const named = line.match(/^(@?)"([^"]+)"$/) || line.match(/^(@)(\S+)$/);
  if (!named || !FULL_PATH.test(named[2]) || (!named[1] && !MODEL_PICTURE.test(named[2]))) return null;
  return { path: named[2], name: fileName(named[2]) };
}

/** Quotes, text and files into one message. A command stays first: what is attached belongs to its argument. */
export function joinMessage(text: string, quotes: string[], files: AttachedFile[]): string {
  const quoted = quotes.map((quote) => quote.split('\n').map((line) => '> ' + line).join('\n') + '\n\n').join('');
  const command = text.match(/^\/[\w-]+[ \t]*/);
  const head = command && quoted ? command[0].trim() + ' ' : '';
  const body = head ? text.slice(command![0].length) : text;
  return (head + quoted + [body, ...files.map(fileLine)].filter(Boolean).join('\n')).trim();
}

/** A message back into its parts (a file named inside a ``` code block stays text). */
export function splitMessage(message: string): MessageParts {
  const { quotes, rest } = splitQuotes(String(message));
  const files: AttachedFile[] = [];
  let fenced = false;
  const text = rest
    .split('\n')
    .filter((line) => {
      if (/^\s*(```|~~~)/.test(line)) fenced = !fenced;
      const file = fenced ? null : fileOfLine(line.trim());
      if (file) files.push(file);
      return !file;
    })
    .join('\n')
    .trim();
  return { quotes, files, text };
}

function splitQuotes(message: string): { quotes: string[]; rest: string } {
  const lines = message.split('\n');
  const quotes: string[][] = [];
  let current: string[] | null = null;
  let i = 0;
  for (; i < lines.length; i++) {
    const line = lines[i];
    if (/^> ?/.test(line)) {
      if (!current) {
        current = [];
        quotes.push(current);
      }
      current.push(line.replace(/^> ?/, ''));
    } else if (!line.trim() && current) current = null;
    else break;
  }
  return { quotes: quotes.map((q) => q.join('\n')), rest: quotes.length ? lines.slice(i).join('\n') : message };
}
