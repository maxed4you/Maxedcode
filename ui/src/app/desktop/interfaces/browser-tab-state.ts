/** A Browser tab's state, as the desktop window reports it (desktop/electron/browser-tabs.js). */
export interface BrowserTabState {
  browser: 'state';
  id: string;
  url: string;
  title: string;
  back: boolean;
  forward: boolean;
  loading: boolean;
  error: string | null;
}
