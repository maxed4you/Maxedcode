/** A way to start a program (agent/maxedcode/models/launch.py): its own start with a model, a script, an own command. */
export interface LaunchWay {
  id: string;
  /** builtin: a model and a context; script: a start script or a command line as it is. */
  type: 'builtin' | 'script';
  /** builtin, found (a script on the disks), own (added by the user), engine (an own engine's start). */
  source: 'builtin' | 'found' | 'own' | 'engine';
  name?: string;
  command?: string;
  /** The address an own way's server answers at. */
  base?: string;
  /** A config file of the engine it starts with. */
  config?: boolean;
  note?: string;
}
