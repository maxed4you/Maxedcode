import { Service, computed, inject, signal } from '@angular/core';
import { ServerApi } from '../server/server-api';
import { AgentSettingsAnswer } from './interfaces/agent-settings-answer';

/** The levels every model server has, until it says which it really has (GET /api/efforts). */
const USUAL_EFFORTS = ['off', 'low', 'medium', 'high', 'ultra'];

/**
 * The agent's own settings (Settings -> maxedcode, kept by the agent in the files of configs/): the model server, the
 * model, the effort level ... and the levels the model server offers.
 */
@Service()
export class AgentSettings {
  private readonly server = inject(ServerApi);

  readonly answer = signal<AgentSettingsAnswer | null>(null);
  /** The effort levels of the model in use, from the fastest to the deepest. */
  readonly efforts = signal<string[]>(USUAL_EFFORTS);

  readonly model = computed(() => String(this.answer()?.effective['model'] ?? ''));
  readonly address = computed(() => String(this.answer()?.effective['base_url'] ?? ''));
  /** The level a chat without its own uses. */
  readonly defaultEffort = computed(() => String(this.answer()?.effective['effort'] || 'medium'));
  readonly modelServer = computed(() => this.answer()?.server ?? null);
  /** The context window of the model in use, 0 while its server does not answer. */
  readonly contextSize = computed(() => (this.modelServer()?.online ? this.modelServer()!.ctx : 0));

  async load(): Promise<void> {
    this.answer.set(await this.server.get<AgentSettingsAnswer>('/api/settings'));
    void this.loadEfforts();
  }

  /** Changes some settings; the answer is the settings as they are now (or an error). */
  async save(changes: Record<string, unknown>): Promise<AgentSettingsAnswer> {
    const answer = await this.server.post<AgentSettingsAnswer>('/api/settings', changes);
    if (!answer.error) {
      this.answer.set(answer);
      void this.loadEfforts(); // another model server may offer other levels
    }
    return answer;
  }

  async loadEfforts(): Promise<void> {
    const answer = await this.server.get<{ efforts?: string[] }>('/api/efforts').catch(() => null);
    if (answer?.efforts?.length) this.efforts.set(answer.efforts);
  }
}
