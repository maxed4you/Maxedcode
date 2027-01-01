import { Service, inject, signal } from '@angular/core';
import { Language } from '../language/language';
import { ServerApi } from '../server/server-api';
import { Toasts } from '../shared/toast/toasts';
import { UpdateInfo } from './interfaces/update-info';

/** The look for a new version runs in the background after the start: the page asks for its result later too. */
const ASK_AGAIN_AFTER = [15_000, 60_000, 240_000];

/** What POST /api/update {install} answers: the version going in, and the server's start mark to wait for. */
interface InstallAnswer {
  restarting?: string;
  boot?: string;
  error?: string;
}

/**
 * Updates of maxedcode (agent/maxedcode/update.py): the version, a newer one downloaded, and "install now" — the
 * server ends, installs and starts again on the same address; the page waits for it and reloads.
 */
@Service()
export class Updates {
  private readonly server = inject(ServerApi);
  private readonly language = inject(Language);
  private readonly toasts = inject(Toasts);

  readonly info = signal<UpdateInfo | null>(null);
  /** The version being installed now: the page shows a veil until the new server answers. */
  readonly installing = signal<string | null>(null);
  /** The install takes long (5 minutes): the veil says so. */
  readonly slow = signal(false);

  /** At the start: says what was just installed or downloaded, and asks again a few times later. */
  start(): void {
    void this.load(true);
    for (const delay of ASK_AGAIN_AFTER) setTimeout(() => this.info()?.ready || this.load(false), delay);
  }

  async load(announce: boolean): Promise<void> {
    const info = await this.server.get<UpdateInfo>('/api/update').catch(() => null);
    if (!info) return;
    this.info.set(info);
    if (announce && info.notice) this.toasts.show(this.language.text('updatedTo') + info.notice, 6000);
    else if (announce && info.ready) this.toasts.show('maxedcode ' + info.ready + this.language.text('updDownloaded'), 6000);
  }

  /** Looks for a newer version now. */
  async check(): Promise<void> {
    const info = await this.server.post<Partial<UpdateInfo>>('/api/update', { check: true }).catch(() => ({}));
    this.info.update((now) => (now ? { ...now, ...info } : now));
  }

  /** Installs the downloaded version now (force: downloads the latest again first, even the same version). */
  async installNow(force: boolean): Promise<void> {
    const answer = await this.server
      .post<InstallAnswer>('/api/update', { install: true, force })
      .catch((error): InstallAnswer => ({ error: String((error as Error).message ?? error) }));
    if (!answer.restarting) {
      const known: Record<string, string> = { busy: 'updBusy', others: 'updOthers', ghosts: 'updGhosts' };
      this.toasts.show(known[answer.error ?? ''] ? this.language.text(known[answer.error!]) : answer.error || this.language.text('opFailed'), 7000);
      void this.load(false);
      return;
    }
    this.installing.set(answer.restarting);
    this.waitForNewServer(answer.boot ?? '', Date.now());
  }

  /** Another `boot` in /api/ping means the new server is up: the page reloads onto it. */
  private waitForNewServer(oldBoot: string, started: number): void {
    setTimeout(async () => {
      try {
        const ping = await fetch('/api/ping').then((response) => response.json());
        if (ping.boot && ping.boot !== oldBoot) {
          location.reload();
          return;
        }
      } catch {
        if (Date.now() - started > 300_000) this.slow.set(true);
      }
      this.waitForNewServer(oldBoot, started);
    }, 700);
  }
}
