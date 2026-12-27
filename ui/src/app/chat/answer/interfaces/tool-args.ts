/** A tool's arguments, parsed; unparseable ones as { _raw }. */
export type ToolArgs = Record<string, unknown> & { _raw?: string };
