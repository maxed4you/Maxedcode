/** A project's own settings were left out until the folder is trusted (maxedcode/trust.py). */
export interface TrustRequest {
  folder: string;
  /** What those settings ask for. */
  keys: string[];
}
