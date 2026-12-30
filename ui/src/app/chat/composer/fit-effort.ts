import { EFFORT_RANK } from './constants/effort-rank';

/**
 * The level really used for a wanted one: itself when the model has it, else the next deeper level it has, else
 * its deepest (as agent/maxedcode/models/efforts.py fit()).
 */
export function fitEffort(wanted: string, levels: string[]): string {
  if (!wanted || levels.includes(wanted) || !EFFORT_RANK.includes(wanted)) return wanted;
  if (wanted === 'off') return levels[0];
  const real = levels.filter((level) => level !== 'off' && level !== 'ultra');
  const deeper = real.filter((level) => level === 'on' || EFFORT_RANK.indexOf(level) > EFFORT_RANK.indexOf(wanted));
  return deeper[0] ?? real[real.length - 1] ?? levels[levels.length - 1];
}
