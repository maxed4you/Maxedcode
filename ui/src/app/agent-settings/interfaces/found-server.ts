/** A model server found on this PC or the local network (GET /api/servers, agent/maxedcode/models/servers.py). */
export interface FoundServer {
  /** Its program's name ("LM Studio"), or "OpenAI-compatible server" for one it does not know. */
  label: string;
  kind: string;
  /** Its address (http://127.0.0.1:1234/v1). */
  base: string;
  /** Another PC of the network that runs it. */
  host?: string;
  running: boolean;
  models?: string[];
  /** The model loaded now (LM Studio, Ollama). */
  loaded?: string | null;
  ctx?: number;
  /** Where the program is installed (a server installed here that does not run). */
  path?: string;
  /** The command that starts it, when maxedcode can (the first start's "Start"), and how to start it by hand. */
  start?: string[] | null;
  how?: string;
}
