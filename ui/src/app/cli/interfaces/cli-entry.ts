/** A skill, custom command, subagent, tool or MCP server of a folder, as GET /api/cli lists it. */
export interface CliEntry {
  name: string;
  description?: string;
  /** A subagent that is an outside program, or an MCP server started by a command. */
  command?: string;
  /** An MCP server reached at an address. */
  url?: string;
  /** The file it is written in (a click opens it). */
  path?: string;
}
