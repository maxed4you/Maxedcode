/** A model a program can start, with what helps to choose. */
export interface LaunchModel {
  id: string;
  name: string;
  /** Where it is (a folder of models). */
  where?: string;
  size?: number;
  params?: string;
  quant?: string;
  /** The most context it takes, and the context it is set up for. */
  max_ctx?: number;
  ctx?: number;
  /** The contexts to offer, and the one picked first. */
  ctxs?: number[];
  pick_ctx?: number;
  vision?: boolean;
  /** Loaded in the program now. */
  loaded?: boolean;
  /** Ollama: a GGUF file of the model folders, imported into Ollama at its first start (no copy: hard links). */
  import?: boolean;
  /** Its MTP head (a file that lets it draft several tokens at once), and whether it is loaded with it. */
  mtp?: string;
  use_mtp?: boolean;
  /** Its reasoning can be switched off, and whether it is on. */
  reasoning?: boolean;
  think?: boolean;
}
