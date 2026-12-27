/** What is chosen for a program on the page and not started yet: the way, the model, the context, the settings. */
export interface LaunchPick {
  way?: string;
  model?: string;
  ctx?: number;
  opts?: Record<string, string>;
  /** "More settings" is open. */
  more?: boolean;
}
