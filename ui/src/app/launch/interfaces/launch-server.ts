import { EngineDraft } from './engine-draft';
import { LaunchModel } from './launch-model';
import { LaunchOption } from './launch-option';
import { LaunchWay } from './launch-way';

/** A program that runs models on this PC, as GET /api/launch lists it (LM Studio, Ollama, llama.cpp, an engine ...). */
export interface LaunchServer {
  kind: string;
  label: string;
  installed: boolean;
  running: boolean;
  /** Its address. */
  base: string;
  /** What is loaded now: its name, model and context. */
  loaded: { label?: string; model?: string | null; ctx?: number };
  ways: LaunchWay[];
  models: LaunchModel[];
  options: LaunchOption[];
  /** The settings chosen last for it. */
  opts: Record<string, string>;
  last_way: string;
  last_model: string | null;
  /** Started from maxedcode (a start from here closes it), or by hand (left alone). */
  by_app?: boolean;
  /** An own engine of the user (its form can be edited). */
  engine?: EngineDraft & { recipe?: string; auto?: boolean };
  /** "other": the servers that run and no program here starts. */
  running_list?: { label?: string; model?: string; ctx?: number; base: string }[];
  /** Folders it looks for model files in. */
  dirs?: string[];
  download?: string;
  /** How to get a first model (ollama pull ...). */
  hint?: string;
}
