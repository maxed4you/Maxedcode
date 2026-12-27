// The window's own markdown: headings, lists (with task boxes), quotes and callouts, tables, code blocks, inline
// marks, links and Windows paths. It is parsed into a tree of blocks and inline pieces; MarkdownView's templates
// draw the tree, so the text itself is only ever shown as text. Only https?:// addresses become links.
import { LANGUAGE_NAMES } from './constants/language-names';
import { highlight } from './highlight';
import { Block, CodeBlock, Inline, ListBlock, ListEntry } from './interfaces/markdown-tree';

const PATH = /^[A-Za-z]:[\\/][^<>"|?*\n]*$/;
const SHELLS = /^(ps|ps1|powershell|pwsh|sh|bash|shell|cmd|bat|console)$/;
const CALLOUT_ICONS: Record<string, string> = { note: 'info', tip: 'bulb', important: 'info', warning: 'alert', caution: 'alert' };
const STARTS_A_BLOCK = /^(\s*(```|~~~)|#{1,6}\s|\s*>|\s*([-*+]|\d+[.)])\s)/;

// ---------- blocks ----------

/** Markdown text as a tree of blocks. */
export function parseMarkdown(source: string): Block[] {
  // every line end becomes \n: "." in the rules below stops at \r and U+2028/2029 too
  const lines = String(source || '').replace(/\r+\n?|[\u2028\u2029]/g, '\n').split('\n');
  const blocks: Block[] = [];
  let i = 0;
  while (i < lines.length) {
    const line = lines[i];

    const fence = line.match(/^\s*(```|~~~)\s*([\w+#.-]*)/);
    if (fence) {
      const code: string[] = [];
      i++;
      while (i < lines.length && !lines[i].trim().startsWith(fence[1])) code.push(lines[i++]);
      i++;
      blocks.push(codeBlock(code.join('\n'), fence[2]));
      continue;
    }

    const heading = line.match(/^(#{1,6})\s+(.*)$/);
    if (heading) {
      blocks.push({ kind: 'heading', level: Math.min(heading[1].length, 4) as 1 | 2 | 3 | 4, content: parseInline(heading[2]) });
      i++;
      continue;
    }

    if (/^\s*([-*_])(\s*\1){2,}\s*$/.test(line)) {
      blocks.push({ kind: 'rule' });
      i++;
      continue;
    }

    if (/^\s*>/.test(line)) {
      const quoted: string[] = [];
      while (i < lines.length && /^\s*>/.test(lines[i])) quoted.push(lines[i++].replace(/^\s*>\s?/, ''));
      blocks.push(quoteOrCallout(quoted));
      continue;
    }

    if (/^\s*\|.*\|\s*$/.test(line) && i + 1 < lines.length && /^\s*\|?\s*:?-{2,}/.test(lines[i + 1])) {
      const rows: string[] = [line, lines[i + 1]];
      i += 2;
      while (i < lines.length && /^\s*\|.*\|\s*$/.test(lines[i])) rows.push(lines[i++]);
      blocks.push(table(rows));
      continue;
    }

    if (/^(\s*)([-*+]|\d+[.)])\s+/.test(line)) {
      const items: { depth: number; text: string }[] = [];
      while (i < lines.length) {
        const item = lines[i].match(/^(\s*)([-*+]|\d+[.)])\s+(.*)$/);
        if (item) {
          items.push({ depth: item[1].length, text: item[3] });
          i++;
        } else if (lines[i].trim() && /^\s{2,}/.test(lines[i]) && items.length) {
          items[items.length - 1].text += '\n' + lines[i].trim();
          i++;
        } else break;
      }
      const ordered = /^\s*\d/.test(line);
      const first = ordered ? Number(line.match(/^\s*(\d+)/)![1]) : 1;
      blocks.push(list(items, ordered, first));
      continue;
    }

    if (!line.trim()) {
      i++;
      continue;
    }

    const paragraph: string[] = [];
    while (i < lines.length && lines[i].trim() && !STARTS_A_BLOCK.test(lines[i])) paragraph.push(lines[i++]);
    if (!paragraph.length) paragraph.push(lines[i++]);
    blocks.push({ kind: 'paragraph', lines: paragraph.map(parseInline) });
  }
  return blocks;
}

function codeBlock(code: string, language: string): CodeBlock {
  const key = String(language || '').toLowerCase();
  return {
    kind: 'code',
    name: LANGUAGE_NAMES[key] || (key ? key.charAt(0).toUpperCase() + key.slice(1) : ''),
    code,
    pieces: highlight(code, key),
    oneCommand: SHELLS.test(key) && code.trim() !== '' && !code.trim().includes('\n'),
  };
}

function quoteOrCallout(quoted: string[]): Block {
  const alert = quoted.length ? quoted[0].match(/^\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]\s*(.*)$/i) : null;
  if (!alert) return { kind: 'quote', blocks: parseMarkdown(quoted.join('\n')) };
  const type = alert[1].toLowerCase();
  return {
    kind: 'callout',
    type,
    icon: CALLOUT_ICONS[type],
    title: alert[2] ? parseInline(alert[2]) : [],
    blocks: parseMarkdown(quoted.slice(1).join('\n')),
  };
}

function table(rows: string[]): Block {
  const split = (row: string) => row.trim().replace(/^\||\|$/g, '').split('|');
  const align = split(rows[1]).map((cell) => {
    const c = cell.trim();
    return /^:-+:$/.test(c) ? 'center' : /-+:$/.test(c) ? 'right' : '';
  });
  const cells = (row: string) => split(row).map((cell) => parseInline(cell.trim()));
  return { kind: 'table', align, head: cells(rows[0]), rows: rows.slice(2).map(cells) };
}

function list(items: { depth: number; text: string }[], ordered: boolean, start: number): ListBlock {
  const depth = items.length ? items[0].depth : 0;
  const entries: ListEntry[] = [];
  for (let k = 0; k < items.length; k++) {
    const own = items[k];
    const nested: { depth: number; text: string }[] = [];
    while (k + 1 < items.length && items[k + 1].depth > depth) nested.push(items[++k]);
    const task = own.text.match(/^\[( |x|X)\]\s+([\s\S]*)$/);
    const body = task ? task[2] : own.text;
    entries.push({
      task: task ? (task[1] === ' ' ? 'open' : 'done') : null,
      lines: body.split('\n').map(parseInline),
      nested: nested.length ? list(nested, ordered, 1) : null,
    });
  }
  return { kind: 'list', ordered, start, entries };
}

// ---------- inline pieces ----------

// The inline rules below are regular expressions over the line's text. They put marks of the Unicode private use
// area into it (taken out of the text first, so the text cannot hold one), and the marks become the tree.
const CODE = '\uE000';
const PATH_MARK = '\uE001';
const LINK_OPEN = '\uE002';
const LINK_CLOSE = '\uE003';
const BARE_LINK = '\uE004';
const STRONG_OPEN = '\uE005';
const STRONG_CLOSE = '\uE006';
const EM_OPEN = '\uE007';
const EM_CLOSE = '\uE008';
const DEL_OPEN = '\uE009';
const DEL_CLOSE = '\uE00A';
const ANY_MARK = /[\uE000-\uE00F]/g;
const MARKED = /\uE000(\d+)\uE000|\uE001(\d+)\uE001|\uE002(\d+)\uE002|\uE004(\d+)\uE004|[\uE003\uE005-\uE00A]/g;

/** One line's pieces: `code`, **bold**, *italic*, ~~struck~~, [links](https://...), bare links and paths. */
export function parseInline(source: string): Inline[] {
  const codes: string[] = [];
  const paths: string[] = [];
  const links: string[] = [];
  let text = String(source).replace(ANY_MARK, '');
  text = text.replace(/`([^`]+)`/g, (_, code: string) => CODE + (codes.push(code) - 1) + CODE);
  // bare paths are kept out of the bold/italic rules (__init__.py)
  text = text.replace(
    /(^|[\s(«])([A-Za-z]:\\[^\s<>"'|?*()«»]*[^\s<>"'|?*()«».,;:!])/g,
    (_, before: string, path: string) => before + PATH_MARK + (paths.push(path) - 1) + PATH_MARK,
  );
  // so are the addresses of links (…/__init__.py)
  text = text
    .replace(/\[([^\]]+)\]\((https?:\/\/[^\s)]+)\)/g, (_, label: string, url: string) => LINK_OPEN + (links.push(url) - 1) + LINK_OPEN + label + LINK_CLOSE)
    .replace(/(^|[\s(])(https?:\/\/[^\s<)]+)/g, (_, before: string, url: string) => before + BARE_LINK + (links.push(url) - 1) + BARE_LINK)
    .replace(/\*\*([^*]+)\*\*/g, STRONG_OPEN + '$1' + STRONG_CLOSE)
    .replace(/__([^_]+)__/g, STRONG_OPEN + '$1' + STRONG_CLOSE)
    .replace(/(^|[^*\w])\*([^*\s][^*]*)\*/g, '$1' + EM_OPEN + '$2' + EM_CLOSE)
    .replace(/~~([^~]+)~~/g, DEL_OPEN + '$1' + DEL_CLOSE);
  return buildTree(text, codes, paths, links);
}

interface Container {
  kind: 'root' | 'strong' | 'em' | 'del' | 'link';
  content: Inline[];
  url?: string;
}

function buildTree(text: string, codes: string[], paths: string[], links: string[]): Inline[] {
  const root: Container = { kind: 'root', content: [] };
  const open: Container[] = [root];
  const top = () => open[open.length - 1];
  const addText = (piece: string) => {
    if (!piece) return;
    const last = top().content[top().content.length - 1];
    if (last && last.kind === 'text') last.text += piece;
    else top().content.push({ kind: 'text', text: piece });
  };
  const openNode = (kind: 'strong' | 'em' | 'del' | 'link', url?: string) => {
    const node: Container = { kind, content: [], url };
    top().content.push(kind === 'link' ? { kind, url: url!, content: node.content } : { kind, content: node.content });
    open.push(node);
  };
  const closeNode = (kind: Container['kind']) => {
    // a mark closed while another one is still open (they overlap): that one ends here too
    const at = open.map((node) => node.kind).lastIndexOf(kind);
    if (at > 0) open.length = at;
  };
  let last = 0;
  for (const match of text.matchAll(MARKED)) {
    addText(text.slice(last, match.index));
    last = match.index! + match[0].length;
    const [mark, code, path, link, bare] = match;
    if (code !== undefined) top().content.push({ kind: 'code', text: codes[+code], isPath: PATH.test(codes[+code]) });
    else if (path !== undefined) top().content.push({ kind: 'path', path: paths[+path] });
    else if (link !== undefined) openNode('link', links[+link]);
    else if (bare !== undefined) top().content.push({ kind: 'link', url: links[+bare], content: [{ kind: 'text', text: links[+bare] }] });
    else if (mark === LINK_CLOSE) closeNode('link');
    else if (mark === STRONG_OPEN) openNode('strong');
    else if (mark === STRONG_CLOSE) closeNode('strong');
    else if (mark === EM_OPEN) openNode('em');
    else if (mark === EM_CLOSE) closeNode('em');
    else if (mark === DEL_OPEN) openNode('del');
    else if (mark === DEL_CLOSE) closeNode('del');
  }
  addText(text.slice(last));
  return root.content;
}
