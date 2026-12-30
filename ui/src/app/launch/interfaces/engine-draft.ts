/** An own engine being added or edited (agent/maxedcode/models/engines.py): how its server is started. */
export interface EngineDraft {
  id?: string;
  name: string;
  /** The command, with {exe} {model} {ctx} {port} where they go (or without {model}: run as it is). */
  command: string;
  /** Folders and file kinds of its models. */
  dirs?: string[];
  exts?: string | string[];
  /** The address of a server started without {port}. */
  base?: string;
}
