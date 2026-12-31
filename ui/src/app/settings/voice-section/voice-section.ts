import { Component, OnDestroy, OnInit, computed, inject, linkedSignal, signal } from '@angular/core';
import { FormField, form } from '@angular/forms/signals';
import { AgentSettings } from '../../agent-settings/agent-settings';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { Layout } from '../../layout/layout';
import { ChoiceBar } from '../../shared/choice-bar/choice-bar';
import { HotkeyField } from '../../shared/hotkey-field/hotkey-field';
import { PickOption } from '../../shared/pick-button/interfaces/pick-option';
import { PickButton } from '../../shared/pick-button/pick-button';
import { Toasts } from '../../shared/toast/toasts';
import { ToggleSwitch } from '../../shared/toggle-switch/toggle-switch';
import { Voice } from '../../voice/voice';
import { WindowSettings } from '../../window-settings/window-settings';
import { SectionHead } from '../section-head/section-head';
import { SettingRow } from '../setting-row/setting-row';
import { SettingsGroup } from '../settings-group/settings-group';
import { SettingsTabs } from '../settings-tabs/settings-tabs';

/** How many requests the model takes at once, as the voice found out. */
interface Slots {
  up: boolean;
  known: boolean;
  total: number;
  free: number;
}

const LOOK_AGAIN = 700; // ms while a download or a lesson goes on
const SPEEDS: [number, string][] = [[0.9, '0.9×'], [1.05, '1×'], [1.2, '1.15×'], [1.35, '1.3×'], [1.5, '1.5×']];

const TABS: [string, string][] = [['jarvis', 'voice.tabJarvis'], ['hear', 'voice.tabHear'], ['speak', 'voice.tabSpeak'], ['work', 'voice.tabWork'], ['rights', 'voice.tabRights']];
/** The bars of the drawn wave (a picture: it does not follow the real voice). */
const WAVE = Array.from({ length: 64 }, (_, n) => {
  const height = 4 + 36 * Math.abs(Math.sin(n * 0.55) * Math.sin(n * 0.17 + 0.6));
  return { x: n * 10 + 3, y: 22 - height / 2, height, delay: `-${((n * 37) % 160) / 100}s` };
});

/**
 * Settings -> Voice: on or off, the one download, then a tab each: Jarvis itself (its name, the hotkey), how it hears
 * (the language, the owner's voice, the microphone), how it speaks, what it says while the agent works, what it may do.
 */
@Component({
  imports: [ChoiceBar, FormField, HotkeyField, LanguagePipe, PickButton, SectionHead, SettingRow, SettingsGroup, SettingsTabs, ToggleSwitch],
  selector: 'mx-voice-section',
  styleUrl: './voice-section.scss',
  templateUrl: './voice-section.html',
})
export class VoiceSection implements OnInit, OnDestroy {
  protected readonly voice = inject(Voice);
  private readonly layout = inject(Layout);
  private readonly agentSettings = inject(AgentSettings);
  private readonly windowSettings = inject(WindowSettings);
  private readonly language = inject(Language);
  private readonly toasts = inject(Toasts);
  private timer: ReturnType<typeof setTimeout> | undefined;
  private quietLooks = 0;

  protected readonly info = this.voice.info;
  protected readonly wave = WAVE;
  protected readonly tabs = computed(() => TABS.map(([key, textKey]) => ({ key, label: this.t(textKey) })));
  /** The tab shown: the one asked for, else the first. */
  protected readonly shown = linkedSignal(() => this.layout.settingsTab() || TABS[0][0]);
  protected readonly devices = signal<{ in: string[]; out: string[] } | null>(null);
  protected readonly slots = signal<Slots | null>(null);
  /** The owner's voice is being learned: the lines to read come from the voice. */
  protected readonly learning = signal(false);
  protected readonly auto = computed(() => this.windowSettings.get('voiceAuto', false));
  protected readonly computer = computed(() => !!this.agentSettings.answer()?.values['computer_tool']);
  protected readonly setting = (key: string) => this.info()?.settings[key];

  /** Its name, as saved until changed (saved when left). */
  protected readonly fields = linkedSignal(() => ({ word: String(this.info()?.settings['word'] ?? '') }));
  protected readonly fieldsForm = form(this.fields);

  protected readonly languageOptions = computed<PickOption[]>(() => {
    const info = this.info();
    if (!info) return [];
    const chosen = info.languages.find(([code]) => code === info.chosen)?.[1] ?? '';
    const autoLabel = this.t('voice.langAuto') + (info.settings['language'] ? '' : ': ' + chosen);
    return [{ value: '', label: autoLabel }, ...info.languages.map(([value, label]) => ({ value, label }))];
  });
  /** What a download or a lesson does now ("Speech recognition 40%"). */
  protected readonly stage = computed(() => {
    const job = this.info()?.job;
    if (!job?.what) return '';
    const [first, second] = job.what.split(' ');
    const name = (part: string) => this.t('voice.st.' + part);
    return name(first) + (second ? ', ' + name(second) : '') + ' ' + Math.round((job.part ?? 0) * 100) + '%';
  });
  protected readonly ownerSub = computed(() => {
    const info = this.info();
    if (!info) return '';
    const on = !!info.settings['owner'] && info.known;
    let sub = this.t(on ? 'voice.ownerOn' : info.known ? 'voice.ownerSub' : 'voice.ownerNew');
    if (on && typeof info.score === 'number' && typeof info.need === 'number') {
      sub += '. ' + this.t('voice.ownerLast').replace('{a}', info.score.toFixed(2)).replace('{b}', info.need.toFixed(2));
    }
    return sub;
  });
  protected readonly sideSub = computed(() => {
    const slots = this.slots();
    if (!this.info()?.running) return '';
    if (!slots) return this.t('voice.slotsWait');
    if (!slots.up) return this.t('voice.slotsOff');
    if (!slots.known) return this.t('voice.slotsUnknown');
    if (slots.total < 2) return this.t('voice.slotsOne');
    return this.t('voice.slotsMany').replace('{n}', String(slots.total)).replace('{f}', String(slots.free));
  });
  protected readonly voices = computed<PickOption[]>(() => [
    ...Array.from({ length: 10 }, (_, n) => ({ value: String(n), label: this.t('voice.voiceN') + ' ' + (n + 1) })),
    ...(this.info()?.windows ? [{ value: '-1', label: this.t('voice.voiceWin') }] : []),
  ]);
  /** Auto (the spoken language's recognizer, named), then every recognizer with its size. */
  protected readonly recognizerOptions = computed<PickOption[]>(() => {
    const info = this.info();
    const models = info?.models?.recognizers ?? [];
    const byLanguage = models.find((m) => m.id === info?.language_recognizer)?.name ?? '';
    return [{ value: '', label: this.t('voice.byLanguage').replace('{x}', byLanguage) }, ...models.map((m) => this.modelOption(m))];
  });
  protected readonly speechOptions = computed<PickOption[]>(() => (this.info()?.models?.speech ?? []).map((m) => this.modelOption(m)));
  protected readonly speeds = SPEEDS.map(([value, label]) => ({ value: String(value), label }));
  protected readonly modes = computed(() => this.options([['auto', 'voice.modeAuto'], ['manual', 'voice.modeManual'], ['plan', 'voice.modePlan']]));
  protected readonly listens = computed(() => this.options([['always', 'voice.listenAlways'], ['name', 'voice.listenName']]));
  protected readonly barges = computed(() => this.options([['any', 'voice.bargeAny'], ['word', 'voice.bargeWord'], ['off', 'voice.bargeOff']]));
  protected readonly orbs = computed(() => this.options([['active', 'voice.orbActive'], ['always', 'voice.orbAlways'], ['off', 'voice.orbOff']]));
  protected readonly follows = computed(() => [0, 6, 12, 20, 40].map((n) => ({ value: String(n), label: n + ' ' + this.t('voice.sec') })));
  protected readonly slotCounts = computed(() => {
    const now = Number(this.setting('slots') ?? 0);
    const counts = [0, 1, 2, 3, 4, 6, 8];
    if (!counts.includes(now)) counts.push(now);
    const slots = this.slots();
    const autoLabel = this.t('voice.slotsAuto') + (slots?.up && slots.known && !now ? ': ' + slots.total : '');
    return counts.map((n) => ({ value: String(n), label: n ? String(n) : autoLabel }));
  });
  protected readonly micOptions = computed(() => this.deviceOptions(this.devices()?.in ?? []));
  protected readonly speakerOptions = computed(() => this.deviceOptions(this.devices()?.out ?? []));

  ngOnInit(): void {
    void this.refresh();
  }

  ngOnDestroy(): void {
    clearTimeout(this.timer);
  }

  protected value(key: string): string {
    const value = this.setting(key);
    return value === undefined || value === null ? '' : String(value);
  }

  protected async set(values: Record<string, unknown>): Promise<void> {
    const answer = await this.voice.post<{ error?: string; settings?: Record<string, unknown> }>({ do: 'settings', values });
    if (answer.error) this.toasts.show(answer.error, 4000);
    else if (answer.settings) this.info.update((info) => (info ? { ...info, settings: answer.settings! } : info));
  }

  /** The numbers of the slots and follow choices go to the voice as numbers. */
  protected setNumber(key: string, value: string): void {
    void this.set({ [key]: Number(value) });
  }

  protected async setLanguage(code: string): Promise<void> {
    await this.set({ language: code });
    void this.refresh();
  }

  /** Another model: what it needs to download shows at once. */
  protected async setModel(key: 'recognizer' | 'speech', id: string): Promise<void> {
    await this.set({ [key]: id });
    void this.refresh();
  }

  protected install(): void {
    void this.voice.install();
  }

  protected async switchService(on: boolean): Promise<void> {
    if (on) this.toasts.show(this.t('voice.starting'), 8000);
    const answer = await this.voice.post<{ error?: string }>({ do: on ? 'start' : 'quit' }).catch(() => ({ error: '?' }));
    if (answer.error && answer.error !== 'stopped') this.toasts.show(this.t('voice.failed') + ': ' + answer.error, 6000);
    setTimeout(() => this.refresh(), on ? 0 : 600);
  }

  protected setAuto(on: boolean): void {
    void this.windowSettings.set('voiceAuto', on);
    if (on) void this.voice.post({ do: 'keep' });
  }

  protected setComputer(on: boolean): void {
    this.agentSettings.save({ computer_tool: on ? true : null }).catch(() => undefined);
  }

  protected setOwner(on: boolean): void {
    if (on && !this.info()?.known) this.learn();
    else void this.set({ owner: on }).then(() => this.refresh());
  }

  protected learn(): void {
    this.learning.set(true);
    this.quietLooks = 0;
    void this.voice.post({ do: 'learn', on: true }).then(() => this.watchLesson());
  }

  protected cancelLesson(): void {
    void this.voice.post({ do: 'learn', on: false });
  }

  protected forget(): void {
    void this.voice.post({ do: 'forget' }).then(() => this.refresh());
  }

  /** The chosen voice says a phrase; Jarvis may be off. */
  protected async sample(): Promise<void> {
    const answer = await this.voice.post<{ error?: string }>({ do: 'sample' }).catch(() => ({ error: '?' }));
    if (answer.error) this.toasts.show(this.t('voice.failed') + ': ' + answer.error, 6000);
  }

  /** Another voice or speed is heard at once, but not in the middle of a talk. */
  protected async setHeard(key: 'voice' | 'speed', value: string): Promise<void> {
    await this.set({ [key]: Number(value) });
    if (!this.voice.attached()) await this.sample();
  }

  protected whyText(why: string): string {
    return this.t('voice.why' + why);
  }

  protected lessonCount(n: number, of: number): string {
    return this.t('voice.read') + ', ' + this.t('voice.ofN').replace('{n}', String(n + 1)).replace('{of}', String(of));
  }

  private async refresh(): Promise<void> {
    const info = await this.voice.load();
    if (info?.running) {
      void this.voice.post<{ in?: string[]; out?: string[] }>({ do: 'devices' }).then((d) => d.in && this.devices.set({ in: d.in, out: d.out ?? [] }));
      void this.voice.post<Slots & { total?: number }>({ do: 'slots' }).then((r) => this.slots.set(r.total !== undefined ? r : null));
    }
    if (info?.job?.busy) this.timer = setTimeout(() => this.refresh(), LOOK_AGAIN);
  }

  /** The lesson: the lines to read until the voice says it is done (a busy PC may answer late). */
  private async watchLesson(): Promise<void> {
    const info = await this.voice.load();
    const job = info?.job ?? {};
    if (info && (job.busy || info.lesson)) {
      this.timer = setTimeout(() => this.watchLesson(), 400);
      return;
    }
    if (!job.error && !info?.running && this.quietLooks++ < 8) {
      this.timer = setTimeout(() => this.watchLesson(), 400);
      return;
    }
    this.learning.set(false);
    if (job.error) this.toasts.show(job.error === 'busy' ? this.t('voice.busy') : job.error, 5000);
    else this.toasts.show(this.t(info?.learned ? 'voice.learned' : 'voice.notLearned'), 4000);
    void this.refresh();
  }

  private modelOption(model: { id: string; name: string; mb: number; ready: boolean }): PickOption {
    return { value: model.id, label: `${model.name} · ${model.mb} ${this.t('voice.mb')}` + (model.ready ? ' · ' + this.t('voice.downloaded') : '') };
  }

  private options(pairs: [string, string][]): PickOption[] {
    return pairs.map(([value, key]) => ({ value, label: this.t(key) }));
  }

  private deviceOptions(names: string[]): PickOption[] {
    return [{ value: '', label: this.t('voice.def') }, ...names.map((name) => ({ value: name, label: name }))];
  }

  private t(key: string): string {
    return this.language.text(key);
  }
}
