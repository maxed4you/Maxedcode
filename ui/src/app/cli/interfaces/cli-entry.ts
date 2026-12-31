/** A skill, custom command, subagent, tool or MCP server of a folder, as GET /api/cli lists it. */
export interface CliEntry {
  name: string;
  description?: string;
  /** An MCP server started by a command. */
  command?: string;
  /** An MCP server reached at an address. */
  url?: string;
  /** An MCP server that signs in with OAuth in the browser, and whether it has. */
  oauth?: boolean;
  signedIn?: boolean;
  /** The file it is written in (a click opens it). */
  path?: string;
}
