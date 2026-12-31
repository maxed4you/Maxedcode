/** The part of xterm's buffer that is read here. */
interface TerminalLines {
  length: number;
  getLine(index: number): { isWrapped: boolean; translateToString(trimRight?: boolean): string } | undefined;
}

/** The last lines a terminal shows, a line it wrapped put together again, without the empty ones at the end. */
export function screenText(buffer: TerminalLines, most = 60): string {
  const lines: string[] = [];
  for (let n = 0; n < buffer.length; n++) {
    const line = buffer.getLine(n);
    if (!line) continue;
    const next = buffer.getLine(n + 1);
    const text = line.translateToString(!next?.isWrapped);
    if (line.isWrapped && lines.length) lines[lines.length - 1] += text;
    else lines.push(text);
  }
  while (lines.length && !lines[lines.length - 1].trim()) lines.pop();
  return lines.slice(-most).join('\n');
}
