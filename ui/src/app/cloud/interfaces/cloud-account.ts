/** A cloud account of the /cloud helper (agent/maxedcode/models/cloud.py): its provider, its key, its models. */
export interface CloudAccount {
  id: string;
  label: string;
  base_url: string;
  has_key: boolean;
  /** The model the agent asks for. */
  model: string;
  models: string[];
}
