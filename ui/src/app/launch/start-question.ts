import { Service, inject, signal } from '@angular/core';
import { AgentSettings } from '../agent-settings/agent-settings';
import { contextLabel } from '../agent-settings/model-names';
import { Chats } from '../chats/chats';
import { Language } from '../language/language';
import { DialogButtonData } from '../shared/modal/interfaces/dialog-button-data';
import { ModalService } from '../shared/modal/modal';
import { Toasts } from '../shared/toast/toasts';
import { BeforeStart } from './interfaces/before-start';
import { MemoryFit } from './interfaces/memory-fit';
import { StartRequest } from './interfaces/start-request';
import { Launcher } from './launcher';

/**
 * The question before every start of a model from the window: a big model must not load by a stray click, and one
 * that works now must not be closed unseen. What runs is looked up anew (about a second), then the person chooses:
 * close it and start, start beside it (both hold graphics memory), or leave everything as it is.
 */
@Service()
export class StartQuestion {
  private readonly launcher = inject(Launcher);
  private readonly agentSettings = inject(AgentSettings);
  private readonly chats = inject(Chats);
  private readonly language = inject(Language);
  private readonly modal = inject(ModalService);
  private readonly toasts = inject(Toasts);

  /** It looks up what runs, or waits for the answer: no other start meanwhile. */
  readonly asking = signal(false);

  /** Asks, then starts. False: nothing was started. */
  async start(request: StartRequest): Promise<boolean> {
    if (this.asking() || this.launcher.busy()) return false;
    this.asking.set(true);
    try {
      const answer = await this.launcher.change({ do: 'before', kind: request.kind, way: request.way, model: request.model, ctx: request.ctx, opts: request.opts });
      if (!answer.before) {
        this.toasts.show(answer.error || this.language.text('opFailed'), 4000);
        return false;
      }
      const choice = await this.ask(request, answer.before);
      if (choice !== 'close' && choice !== 'start') return false;
      const close = choice === 'close' ? answer.before.running.filter((one) => !one.ends).map(({ kind, base }) => ({ kind, base })) : [];
      const { kind, way, model = null, ctx = null, opts = null } = request;
      await this.launcher.act({ do: 'start', kind, way, model, ctx, opts, close });
      return true;
    } finally {
      this.asking.set(false);
    }
  }

  /** Turns off the model started from here, and only that; asked first when an answer is being written with it. */
  async turnOff(base: string): Promise<void> {
    if (this.launcher.busy()) return;
    const t = (key: string) => this.language.text(key);
    if (this.cutsAnswer([base]) && !(await this.modal.confirm({ title: t('start.offModel'), content: t('start.offAsk'), confirmLabel: t('start.off'), danger: true }))) {
      return;
    }
    await this.launcher.act({ do: 'stop', ours: true });
  }

  private ask(request: StartRequest, before: BeforeStart): Promise<string | undefined> {
    const t = (key: string, values?: Record<string, string | number>) => this.language.text(key, values);
    const title = t('start.ask', { what: request.name + (request.ctx ? ' · ' + contextLabel(request.ctx) : '') });
    const cancel: DialogButtonData = { name: t('cancel'), action: () => 'cancel' };
    const needs = this.needs(before.fit);
    if (!before.running.length) {
      return this.modal.openModal<string>({ title, content: [t('start.nothing'), ...needs].join('\n'), buttons: [cancel, { name: t('runStart'), kind: 'main', action: () => 'start' }] });
    }
    const beside = before.beside && before.running.some((one) => !one.ends);
    const cutsAnswer = this.cutsAnswer(before.running.map((one) => one.base));
    const lines = [t('start.now'), ...before.running.map((one) => '• ' + this.describe(one))];
    if (cutsAnswer) lines.push('', t('start.cutsAnswer'));
    if (beside) lines.push('', t('start.both'));
    lines.push(...needs);
    // an answer is being written with it: Enter does not close it
    const close: DialogButtonData = { name: t('start.close'), kind: cutsAnswer ? 'danger' : 'main', action: () => 'close' };
    const buttons = beside ? [close, { name: t('start.beside'), action: () => 'start' }, cancel] : [cancel, close];
    return this.modal.openModal<string>({ title, content: lines.join('\n'), buttons });
  }

  /** The lines about memory, after an empty one; none when nothing is known. */
  private needs(fit: MemoryFit | null | undefined): string[] {
    if (!fit) return [];
    const { weights, context, graphics, memory } = fit;
    const lines = ['', context === null ? this.language.text('start.fitModel', { weights }) : this.language.text('start.fit', { weights, context })];
    if (graphics !== null && memory !== null) lines.push(this.language.text(fit.free ? 'start.fitFree' : 'start.fitAll', { graphics, memory }));
    if (fit.where) lines.push(this.language.text('start.fit.' + fit.where));
    return lines;
  }

  private describe(one: BeforeStart['running'][number]): string {
    const model = [one.model, one.ctx ? contextLabel(one.ctx) : ''].filter(Boolean).join(' · ');
    return [model, one.label, one.by_app ? '' : this.language.text('byHand')].filter(Boolean).join(', ');
  }

  /** An answer is being written now with one of these servers. */
  private cutsAnswer(bases: string[]): boolean {
    const plain = (address: string) => address.replace(/\/+$/, '').toLowerCase();
    const used = plain(this.agentSettings.address());
    return bases.some((base) => plain(base) === used) && this.chats.list().some((chat) => chat.running);
  }
}
