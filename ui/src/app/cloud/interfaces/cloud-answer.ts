import { CloudAccount } from './cloud-account';

/** What GET / POST /api/cloud answers: the accounts (the first is the default) and the helper's options. */
export interface CloudAnswer {
  /** The agent has the helper; off, it does not know of it (the keys stay). */
  enabled: boolean;
  accounts: CloudAccount[];
  /** The providers the helper knows: name -> address. */
  providers: Record<string, string>;
  /** Subagents may ask the cloud too. */
  allow_subagents: boolean;
  /** A task goes to the cloud without asking first. */
  auto_approve: boolean;
  max_tokens: number | null;
  /** What each model is good for (written by the agent after a web search, editable). */
  notes: Record<string, string>;
  /** The result of a test of a key. */
  test?: string;
  error?: string;
}
