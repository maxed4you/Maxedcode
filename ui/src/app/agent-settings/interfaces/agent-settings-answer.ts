import { ModelServer } from './model-server';

/** What GET / POST /api/settings answers: Settings -> maxedcode (agent/maxedcode/settings/appsettings.py). */
export interface AgentSettingsAnswer {
  /** What the user set. */
  values: Record<string, unknown>;
  /** What is in use (the user's value, else the config's, else the default). */
  effective: Record<string, unknown>;
  server: ModelServer;
  /** No model server has been set up yet: the window offers the first-start picker. */
  setup_needed?: boolean;
  search_engines?: string[];
  /** The agent can be allowed to use the windows of this computer (Windows). */
  desktop?: boolean;
  error?: string;
}
