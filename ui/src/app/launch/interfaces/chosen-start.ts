import { LaunchModel } from './launch-model';
import { LaunchWay } from './launch-way';

/** How a program would start now: the way, its object, the model, the context and the settings. */
export interface ChosenStart {
  way: string;
  wayObject: LaunchWay | null;
  model: LaunchModel | null;
  ctx: number;
  opts: Record<string, string>;
}
