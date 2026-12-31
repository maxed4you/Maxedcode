import { PickOption } from '../shared/pick-button/interfaces/pick-option';

/** Usual numbers to pick from, with the one that is set among them, each named by `label`. */
export function numberOptions(usual: number[], now: number | null | undefined, label: (n: number) => string): PickOption[] {
  const all = now && !usual.includes(now) ? [...usual, now].sort((a, b) => a - b) : usual;
  return all.map((n) => ({ value: String(n), label: label(n) }));
}
