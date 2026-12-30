/** An address typed into a Browser tab: the page to open, or the key of the text that says what is wrong. */
export type BrowserAddress = { url: string; title: string } | { error: string };
