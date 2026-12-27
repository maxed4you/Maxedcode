/** 12345 -> "12.3K", 999 -> "999". */
export function shortNumber(n: number): string {
  return n >= 1000 ? (n / 1000).toFixed(1).replace(/\.0$/, '') + 'K' : String(n);
}
