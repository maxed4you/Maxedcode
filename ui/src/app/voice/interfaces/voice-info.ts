import { VoiceModel } from './voice-model';

/** What GET /api/voice answers (agent/maxedcode/voice): its state, its settings, what it downloads or learns. */
export interface VoiceInfo {
  /** Its packages and models are there. */
  ready: boolean;
  /** Its process runs. */
  running: boolean;
  settings: Record<string, unknown>;
  /** This is Windows: the hotkey, the control of the computer and Windows' own voice are only there. */
  windows?: boolean;
  /** A download or a voice lesson going on: what, how far (0-1), how it failed. */
  job?: { busy?: boolean; what?: string; part?: number; error?: string };
  /** The spoken languages: [code, name]. */
  languages: [string, string][];
  /** The language used when none is picked. */
  chosen: string;
  /** How much one download is. */
  need_mb?: number;
  /** The names it answers to now, for the field's hint. */
  names?: string;
  /** The owner's voice is learned; the last phrase's likeness and the likeness needed. */
  known?: boolean;
  learned?: boolean;
  score?: number;
  need?: number;
  /** The line to read aloud while it learns the owner's voice. */
  lesson?: { n: number; of: number; line: string; why?: string } | null;
  /** A sentence to listen to the voice with. */
  sample?: string;
  /** The models it can use: recognizers and voices that speak. */
  models?: { recognizers: VoiceModel[]; speech: VoiceModel[] };
  /** The recognizer the spoken language uses when none is picked. */
  language_recognizer?: string;
}
