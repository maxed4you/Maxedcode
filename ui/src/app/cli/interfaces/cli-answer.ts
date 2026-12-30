import { CliEntry } from './cli-entry';
import { CliHook } from './cli-hook';
import { CliRule } from './cli-rule';
import { MemoryFile } from './memory-file';

/** What GET / POST /api/cli answers for a folder (agent/maxedcode/webapp/appcli.py): what the terminal's commands edit. */
export interface CliAnswer {
  cwd: string;
  skills: CliEntry[];
  commands: CliEntry[];
  agents: CliEntry[];
  tools: CliEntry[];
  mcp: CliEntry[];
  hooks: CliHook[];
  rules: Record<'allow' | 'deny' | 'ask', CliRule[]>;
  memory: MemoryFile[];
  /** Where each list is kept: rules, mcp, settings. */
  files: Record<string, string>;
  /** Limits of the outside subagents: seconds, and characters of their answer. */
  agent_timeout: number | null;
  agent_out: number | null;
  error?: string;
}
