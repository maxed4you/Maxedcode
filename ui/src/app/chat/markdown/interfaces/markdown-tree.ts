// The tree markdown is parsed into (markdown.ts) and the templates draw.
import { CodePiece } from './code-piece';

/** A piece of a line. */
export type Inline =
  | { kind: 'text'; text: string }
  | { kind: 'strong' | 'em' | 'del'; content: Inline[] }
  | { kind: 'code'; text: string; isPath: boolean }
  | { kind: 'link'; url: string; content: Inline[] }
  | { kind: 'path'; path: string };

/** One line of a list or paragraph: its pieces. */
export type InlineLine = Inline[];

export interface ListEntry {
  task: 'open' | 'done' | null;
  lines: InlineLine[];
  nested: ListBlock | null;
}

export interface ListBlock {
  kind: 'list';
  ordered: boolean;
  start: number;
  entries: ListEntry[];
}

export interface CodeBlock {
  kind: 'code';
  /** The language's name in the head; '' when the block has no language (the head says "code"). */
  name: string;
  code: string;
  pieces: CodePiece[];
  /** A one-line shell command: it can be sent to a terminal. */
  oneCommand: boolean;
}

export type Block =
  | { kind: 'heading'; level: 1 | 2 | 3 | 4; content: Inline[] }
  | { kind: 'paragraph'; lines: InlineLine[] }
  | { kind: 'rule' }
  | { kind: 'quote'; blocks: Block[] }
  | { kind: 'callout'; type: string; icon: string; title: Inline[]; blocks: Block[] }
  | { kind: 'table'; align: string[]; head: Inline[][]; rows: Inline[][][] }
  | ListBlock
  | CodeBlock;
