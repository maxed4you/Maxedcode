/** An address typed into a Browser tab: the page to open, or the key of the text that says what is wrong. */
export type BrowserAddress = { url: string; title: string } | { error: string };

/** Reads what was typed: "example.com" means https://example.com; only http(s), no user names, not this window. */
export function browserAddress(typed: string, ownOrigin: string): BrowserAddress {
  const text = typed.trim();
  if (!text) return { error: 'bErrEmpty' };
  if (text.length > 16384) return { error: 'bErrInvalid' };
  let url: URL;
  try {
    // "localhost:3000" has no scheme of its own: a number after the colon is a port
    url = new URL(/^[A-Za-z][A-Za-z\d+.-]*:(?!\d+(?:[/?#]|$))/.test(text) ? text : 'https://' + text);
  } catch {
    return { error: 'bErrInvalid' };
  }
  if (url.username || url.password) return { error: 'bErrCredentials' };
  if (url.protocol !== 'https:' && url.protocol !== 'http:') return { error: 'bErrProtocol' };
  if (url.origin === ownOrigin) return { error: 'bErrSelf' };
  return { url: url.href, title: url.hostname };
}
