/** One of the last servers the agent used (Settings -> Connection, one click back). */
export interface RecentServer {
  label: string;
  base_url: string;
  model?: string;
  server?: string;
  /** A cloud: its key is not kept with it, so it needs one again. */
  cloud?: boolean;
}
