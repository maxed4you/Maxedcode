import { RecentServer } from './recent-server';

/** The model server the agent uses, as GET /api/settings describes it. */
export interface ModelServer {
  online: boolean;
  /** Its models (the one in use first, when it says). */
  models: string[];
  /** The context window in tokens. */
  ctx: number;
  /** Which program it is: lmstudio, ollama, llamacpp, openai ... ('' when not known). */
  kind: string;
  /** On this computer or its network, not a cloud. */
  local?: boolean;
  has_key?: boolean;
  /** The last characters of the saved key, so the user knows which one it is. */
  key_end?: string;
  /** The model server was started by maxedcode (Settings -> Start models). */
  started_here?: string | null;
  /** The clouds the agent knows: [name, address]. */
  clouds?: [string, string][];
  recent?: RecentServer[];
}
