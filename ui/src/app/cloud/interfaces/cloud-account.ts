/** A cloud account of the /cloud helper (agent/maxedcode/models/cloud.py): its provider, its key, its models. */
export interface CloudAccount {
  id: string;
  label: string;
  base_url: string;
  has_key: boolean;
  /** The model the agent asks for. */
  model: string;
  models: string[];
  /** The models asked before: '' when it answered, else why it did not. A model never asked is not here. */
  health?: Record<string, string>;
}
