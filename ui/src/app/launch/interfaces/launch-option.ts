/**
 * One setting of a program's start (GPU offload, cache format ...). Its label, hint and choice names are keys of
 * texts.csv; a name that is no key (a version's file) is shown as it is.
 */
export interface LaunchOption {
  key: string;
  /** "text": a free text field (own flags, environment); else a choice. */
  type?: 'text';
  label: string;
  hint?: string | null;
  /** [value, name] pairs; "" keeps the program's own default. */
  choices?: [string, string][];
  default?: string;
}
