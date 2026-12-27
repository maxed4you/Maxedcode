/** One of the last starts: a click starts it the same way again. */
export interface LaunchRecent {
  kind: string;
  label: string;
  way: string;
  name?: string;
  model?: string;
  ctx?: number;
}
