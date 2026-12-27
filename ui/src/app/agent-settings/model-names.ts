/** A model's name as the window shows it: no folder, no publisher, no ".gguf" or ".basalt", no "-00001-of-00003". */
export function shortModelName(model: string): string {
  return String(model ?? '')
    .split(/[\\/]/)
    .pop()!
    .replace(/\.(gguf|basalt)$/i, '')
    .replace(/-0+1-of-\d+$/, '');
}

/** A context window as people say it: 65536 -> "64K", 200000 -> "200K" (a cloud's round number is a thousand). */
export function contextLabel(tokens: number): string {
  const unit = tokens % 1024 ? 1000 : 1024;
  return tokens >= 1_000_000 ? +(tokens / unit / unit).toFixed(1) + 'M' : Math.round(tokens / unit) + 'K';
}

/** A server's address as people read it: "127.0.0.1:1234" instead of "http://127.0.0.1:1234/v1". */
export function shortAddress(url: string): string {
  return String(url ?? '').replace(/^https?:[/][/]/, '').replace(/[/]v1[/]?$/, '');
}
