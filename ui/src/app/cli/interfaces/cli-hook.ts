/** A hook of hooks.json: the event, which tools it matches, and what it runs. */
export interface CliHook {
  event: string;
  matcher?: string;
  command?: string;
  description?: string;
  path?: string;
}
