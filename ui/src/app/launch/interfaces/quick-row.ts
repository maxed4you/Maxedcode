import { LaunchModel } from './launch-model';
import { LaunchServer } from './launch-server';

/** One row of the small start window: a model of a program, or a way of its own to start (a script, a config). */
export interface QuickRow {
  /** The program and the model or way: one of a kind in the list. */
  key: string;
  server: LaunchServer;
  way: string;
  name: string;
  model: LaunchModel | null;
}
