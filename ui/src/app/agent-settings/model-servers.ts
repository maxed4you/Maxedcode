import { Service, inject, signal } from '@angular/core';
import { Language } from '../language/language';
import { ServerApi } from '../server/server-api';
import { Toasts } from '../shared/toast/toasts';
import { AgentSettings } from './agent-settings';
import { FoundServer } from './interfaces/found-server';

/**
 * The model servers there are: those found on this PC (GET /api/servers) and, when asked, on the local network
 * (GET /api/servers?lan=1, it takes a while), and connecting the agent to one of them.
 */
@Service()
export class ModelServers {
  private readonly server = inject(ServerApi);
  private readonly agentSettings = inject(AgentSettings);
  private readonly language = inject(Language);
  private readonly toasts = inject(Toasts);

  /** Servers of this PC; null while it looks. */
  readonly found = signal<FoundServer[] | null>(null);
  /** Servers of the network: null until asked, 'busy' while it looks. */
  readonly onNetwork = signal<FoundServer[] | 'busy' | null>(null);
  /** The networks looked at, said when nothing was found there. */
  readonly networks = signal<string[]>([]);

  async scan(): Promise<void> {
    this.found.set(null);
    const answer = await this.server.get<{ servers?: FoundServer[] }>('/api/servers').catch(() => ({ servers: [] }));
    this.found.set(answer.servers ?? []);
  }

  async scanNetwork(): Promise<void> {
    this.onNetwork.set('busy');
    const answer = await this.server
      .get<{ servers?: FoundServer[]; nets?: string[] }>('/api/servers?lan=1')
      .catch(() => ({ servers: [], nets: [] }));
    this.onNetwork.set(answer.servers ?? []);
    this.networks.set(answer.nets ?? []);
  }

  /**
   * The agent works with this server from now on. LM Studio and Ollama list every downloaded model: the loaded one
   * is pinned (asking for another makes them load it).
   */
  async connect(found: FoundServer): Promise<boolean> {
    const pinned = (found.kind === 'lmstudio' || found.kind === 'ollama') && found.loaded ? found.loaded : null;
    return this.use({ base_url: found.base, server: found.kind || null, model: pinned }, found.label || found.base);
  }

  /** Any address the user typed ("192.168.0.10", "ip:port", a URL): the server finds what answers there. */
  connectToAddress(address: string): Promise<boolean> {
    return this.use({ base_url: address, server: null, model: null }, address);
  }

  private async use(changes: Record<string, unknown>, name: string): Promise<boolean> {
    const answer = await this.agentSettings.save(changes).catch((error) => ({ error: String(error.message ?? error), server: null }));
    if (answer.error) {
      this.toasts.show(answer.error, 4000);
      return false;
    }
    const online = !!answer.server?.online;
    this.toasts.show(this.language.text(online ? 'connected' : 'offline') + ': ' + name, 2500);
    return true;
  }
}
