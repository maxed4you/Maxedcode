import { Service, inject, signal } from '@angular/core';
import { Chats } from '../chats/chats';
import { ServerApi } from './server-api';

const EVERY = 10_000;

/** What GET /api/ping answers: the chats whose turn runs now, and when the server started. */
interface Ping {
  running: string[];
  boot: string;
}

/**
 * Asks the server every 10 seconds whether it is there and which chats run a turn. When it does not answer the
 * window says so; when a turn ended, the chat list is read again and that chat gets the "finished" dot.
 */
@Service()
export class ServerStatus {
  private readonly server = inject(ServerApi);
  private readonly chats = inject(Chats);
  private running: string[] = [];

  readonly connected = signal(true);

  start(): void {
    setInterval(() => this.ask(), EVERY);
  }

  private async ask(): Promise<void> {
    try {
      const ping = await this.server.get<Ping>('/api/ping');
      this.connected.set(true);
      const now = ping.running ?? [];
      this.running.filter((id) => !now.includes(id)).forEach((id) => this.chats.markUnseen(id));
      if (now.join(',') !== this.running.join(',')) this.chats.load().catch(() => undefined);
      this.running = now;
    } catch {
      this.connected.set(false);
    }
  }
}
