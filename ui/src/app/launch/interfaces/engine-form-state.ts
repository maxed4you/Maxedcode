import { EngineDraft } from './engine-draft';

/**
 * The "add an engine" form: picking a program, file or folder; choosing one of several found there; editing what
 * the server made of it.
 */
export interface EngineFormState {
  step: 'pick' | 'choose' | 'edit';
  path?: string;
  choices?: { label: string; path: string }[];
  engine?: EngineDraft;
  /** The program is one maxedcode knows, with this many models found. */
  known?: boolean;
  models?: number;
  error?: string;
  busy?: boolean;
}
