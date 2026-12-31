import { Service, inject, signal } from '@angular/core';
import { LeftRunning } from '../launch/interfaces/left-running';
import { Launcher } from '../launch/launcher';
import { Language } from '../language/language';
import { Layout } from '../layout/layout';
import { ServerApi } from '../server/server-api';
import { DialogButtonData } from '../shared/modal/interfaces/dialog-button-data';
import { ModalService } from '../shared/modal/modal';
import { Toasts } from '../shared/toast/toasts';
import { AgentSettings } from './agent-settings';
import { ModelDown } from './interfaces/model-down';
import { ModelState } from './interfaces/model-state';
import { contextLabel } from './model-names';

const LOOK_EVERY = 5000; // ms between two looks at the model server on this computer
const SAY_AFTER = 300; // ms: what can start it is not known by then, so the window says that it looks

/**
 * Whether the agent's model server answers: looked at every 5 seconds while the window is open (only a server on
 * this computer, a cloud is never asked that often), so "connected" turns off when it is stopped and on when it
 * runs again; the same once it tells its context window, which it cannot while its model loads. A message sent while it is off stays in the input, and the person is asked what to start, as the
 * terminal does: the same start again, another model here, another server, the settings folder. Once a model started here
 * is ready, the message goes by itself.
 */
@Service()
export class ModelServerState {
  private readonly server = inject(ServerApi);
  private readonly agentSettings = inject(AgentSettings);
  private readonly launcher = inject(Launcher);
  private readonly modal = inject(ModalService);
  private readonly language = inject(Language);
  private readonly layout = inject(Layout);
  private readonly toasts = inject(Toasts);
  private timer: ReturnType<typeof setInterval> | undefined;
  /** What can start the server again: looked up (seconds) as soon as it is off, so the question comes at once. */
  private offer: Promise<ModelDown | null> | null = null;
  private offerFor = '';
  /** The message that waits for the answer; null: nothing is asked now. */
  private asking: (() => void) | null = null;

  /** The context window the server told last: the settings are read again when it tells another one. */
  private told = 0;
  /** The same for the model it named last. */
  private named = '';

  /** The model server on this computer takes a connection; null: it is elsewhere, or not looked at yet. */
  readonly up = signal<boolean | null>(null);
  /** A model started from here that still holds memory, whatever server the agent uses now. */
  readonly ours = signal<LeftRunning | null>(null);

  watch(): void {
    if (this.timer) return;
    this.timer = setInterval(() => void this.look(), LOOK_EVERY);
  }

  /** Before a message goes: false when the model server here is off (0.5 s to tell); then, while the message is
   * back in the input, what can start it is looked up and the person is asked. `send` runs when the model they
   * started is ready. */
  async ready(send: () => void): Promise<boolean> {
    if (this.launcher.busy()) {
      this.launcher.whenStarted(send); // a model loads now; its server may answer already
      return false;
    }
    const state = await this.look();
    if (!state?.local || state.up) return true;
    void this.askWhatToStart(send);
    return false;
  }

  /** One question at a time: Send pressed again while it is looked up or open only changes the message that waits. */
  private async askWhatToStart(send: () => void): Promise<void> {
    const asked = !!this.asking;
    this.asking = send;
    if (asked) return;
    const saying = setTimeout(() => this.toasts.show(this.language.text('modelDown.looking'), 30_000), SAY_AFTER);
    try {
      const known = await this.offer;
      const offer = known?.down ? known : await this.lookUpOffer();
      clearTimeout(saying);
      this.toasts.message.set(null);
      if (offer?.down) await this.offerStart(offer);
    } finally {
      clearTimeout(saying);
      this.asking = null;
      this.offer = null; // a start changes it
    }
  }

  private lookUpOffer(): Promise<ModelDown | null> {
    return this.server.get<ModelDown>('/api/model-down').catch(() => null);
  }

  private async look(): Promise<ModelState | null> {
    const state = await this.server.get<ModelState>('/api/model-state').catch(() => null);
    if (!state) return null;
    this.up.set(state.local ? state.up : null);
    this.ours.set(state.ours ?? null);
    if (!state.local || state.up || this.offerFor !== state.base) this.offer = null;
    if (state.local && !state.up && !this.launcher.busy()) {
      this.offerFor = state.base;
      this.offer ??= this.lookUpOffer();
    }
    const shown = this.agentSettings.modelServer();
    if (!shown) return state;
    const told = state.ctx ?? 0;
    const named = state.model ?? '';
    const news =
      (!!told && told !== this.told && (told !== shown.ctx || !shown.online || !this.agentSettings.model())) ||
      (!!named && named !== this.named && named !== this.agentSettings.model());
    this.told = told;
    this.named = named;
    if (news || (state.local && state.up !== shown.online)) {
      // stopped or started outside the window, or its model is loaded now: the settings and Start models show it
      await this.agentSettings.load().catch(() => undefined);
      if (this.launcher.data()) void this.launcher.load();
    }
    return state;
  }

  private async offerStart(offer: ModelDown): Promise<void> {
    const t = (key: string, values?: Record<string, string | number>) => this.language.text(key, values);
    const label = offer.label || t('modelDown.theServer');
    const buttons: DialogButtonData[] = [];
    if (offer.again) {
      const ctx = offer.again.ctx ? ' · ' + t('modelDown.context', { ctx: contextLabel(offer.again.ctx) }) : '';
      buttons.push({ name: t('modelDown.again', { label: offer.again.label, what: offer.again.what }) + ctx, kind: 'main', action: () => 'again' });
    }
    buttons.push(
      !offer.again && offer.program
        ? { name: t('modelDown.program', { label: offer.program.label }), kind: 'main', action: () => 'launch' }
        : { name: t('modelDown.local'), action: () => 'launch' },
      { name: t('modelDown.server'), action: () => 'conn' },
      { name: t('modelDown.folder'), action: () => 'folder' },
      { name: t('modelDown.notNow'), action: () => 'later' },
    );
    const content = t('modelDown.text', { base: offer.base }) + '\n' + t('modelDown.settings', { file: offer.settings ?? '' });
    const pick = await this.modal.openModal<string>({ title: t('modelDown.title', { label }), content, buttons });
    this.launcher.whenStarted(pick === 'again' || pick === 'launch' ? this.asking : null);
    if (pick === 'again' && offer.again) {
      const again = offer.again;
      this.toasts.show(t('modelDown.starting', { label: again.label }), 6000);
      await this.launcher.act({ do: 'start', kind: again.kind, way: again.way, model: again.model, ctx: again.ctx, opts: null });
    } else if (pick === 'launch' || pick === 'conn') {
      this.layout.openSettings(pick);
    } else if (pick === 'folder') {
      await this.server.post('/api/open', { path: offer.configs }).catch(() => undefined);
    }
  }
}
