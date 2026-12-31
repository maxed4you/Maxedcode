import { Component, ElementRef, Injector, OnInit, afterNextRender, computed, inject, output, signal } from '@angular/core';
import { FormField, form } from '@angular/forms/signals';
import { contextLabel, shortModelName } from '../../agent-settings/model-names';
import { sizeText } from '../../chat/message/size-text';
import { Language } from '../../language/language';
import { LanguagePipe } from '../../language/language-pipe';
import { ChoiceBar } from '../../shared/choice-bar/choice-bar';
import { Icon } from '../../shared/icon/icon';
import { LaunchRecent } from '../interfaces/launch-recent';
import { LaunchServer } from '../interfaces/launch-server';
import { QuickGroup } from '../interfaces/quick-group';
import { QuickRow } from '../interfaces/quick-row';
import { QuickRunning } from '../interfaces/quick-running';
import { StartRequest } from '../interfaces/start-request';
import { Launcher } from '../launcher';
import { recentStart } from '../recent-start';
import { StartQuestion } from '../start-question';

/** More rows than this: a field to find one by its name. */
const SEARCH_FROM = 8;

/**
 * The small start window over the input (/local of the terminal in one place): what runs now, the last starts (a
 * click each), every model and own way of the programs found here; the one picked shows its context and Start. Before
 * anything starts StartQuestion asks. All the rest (a program's settings, engines) is in Settings -> Start models.
 */
@Component({
  selector: 'mx-quick-start',
  imports: [ChoiceBar, FormField, Icon, LanguagePipe],
  templateUrl: './quick-start.html',
  styleUrl: './quick-start.scss',
})
export class QuickStart implements OnInit {
  protected readonly launcher = inject(Launcher);
  protected readonly question = inject(StartQuestion);
  private readonly language = inject(Language);
  private readonly page = inject<ElementRef<HTMLElement>>(ElementRef);
  private readonly injector = inject(Injector);

  /** Back to the menu it was opened from. */
  readonly back = output<void>();
  /** Settings -> Start models is asked for. */
  readonly settings = output<void>();
  /** A start began: nothing is left to do here. */
  readonly started = output<void>();

  protected readonly typed = signal({ words: '' });
  protected readonly search = form(this.typed);
  private readonly pickedKey = signal('');
  private readonly pickedContext = signal(0);

  protected readonly running = computed<QuickRunning[]>(() => {
    const data = this.launcher.data();
    return (data?.servers ?? [])
      .filter((s) => s.running)
      .flatMap((s) =>
        s.kind === 'other' && s.running_list?.length
          ? s.running_list.map((one) => ({ base: one.base, text: this.loadedText(one, one.label), fromHere: one.base === data?.ours?.base }))
          : [{ base: s.base, text: this.loadedText(s.loaded, s.label), fromHere: !!s.by_app }],
      );
  });
  protected readonly recent = computed(() => (this.typed().words.trim() ? [] : (this.launcher.data()?.recent ?? []).slice(0, 3)));
  /** Every program that can start something: the one that runs first, then the one started last. */
  private readonly all = computed<QuickGroup[]>(() => {
    const data = this.launcher.data();
    const rank = (s: LaunchServer) => (s.running ? 0 : s.kind === data?.last ? 1 : 2);
    return [...(data?.servers ?? [])]
      .sort((a, b) => rank(a) - rank(b))
      .map((server) => ({ kind: server.kind, label: server.label || this.language.text('otherKind'), rows: this.rowsOf(server) }))
      .filter((group) => group.rows.length);
  });
  protected readonly searchable = computed(() => this.all().reduce((n, group) => n + group.rows.length, 0) > SEARCH_FROM);
  protected readonly groups = computed(() => {
    const words = this.typed().words.toLowerCase().split(/\s+/).filter(Boolean);
    const fits = (group: QuickGroup, row: QuickRow) => words.every((word) => (group.label + ' ' + row.name).toLowerCase().includes(word));
    return this.all()
      .map((group) => ({ ...group, rows: group.rows.filter((row) => fits(group, row)) }))
      .filter((group) => group.rows.length);
  });
  protected readonly picked = computed(() => {
    const key = this.pickedKey();
    return this.all().flatMap((group) => group.rows).find((row) => row.key === key) ?? null;
  });
  protected readonly context = computed(() => this.pickedContext() || this.picked()?.model?.pick_ctx || 0);
  protected readonly contexts = computed(() => (this.picked()?.model?.ctxs ?? []).map((ctx) => ({ value: String(ctx), label: contextLabel(ctx) })));
  /** The model asked for is loaded with this context: nothing to start. */
  protected readonly alreadyRuns = computed(() => {
    const row = this.picked();
    const loaded = row?.server.loaded?.ctx;
    return !!row?.model?.loaded && row.server.running && (!loaded || loaded === this.context());
  });

  ngOnInit(): void {
    void this.launcher.load();
  }

  protected sizeOf(row: QuickRow): string {
    return row.model?.size ? sizeText(row.model.size, this.language) : '';
  }

  protected recentName(recent: LaunchRecent): string {
    return recentStart(recent, []).name;
  }

  protected recentAbout(recent: LaunchRecent): string {
    return [recent.label, recent.ctx ? contextLabel(recent.ctx) : ''].filter(Boolean).join(' · ');
  }

  protected pick(row: QuickRow): void {
    this.pickedKey.set(row.key);
    this.pickedContext.set(0);
    // the contexts and Start take room from the list: the row picked stays in sight
    afterNextRender(() => this.page.nativeElement.querySelector('.row.on')?.scrollIntoView?.({ block: 'nearest' }), { injector: this.injector });
  }

  protected pickContext(ctx: string): void {
    this.pickedContext.set(Number(ctx));
  }

  protected startAgain(recent: LaunchRecent): void {
    void this.start(recentStart(recent, this.launcher.data()?.servers ?? []));
  }

  protected startPicked(): void {
    const row = this.picked();
    if (!row) return;
    const { server, model, way, name } = row;
    void this.start({ kind: server.kind, label: server.label, name, way, model: model?.id, ctx: model ? this.context() : null, opts: model ? server.opts : null });
  }

  private async start(request: StartRequest): Promise<void> {
    if (await this.question.start(request)) this.started.emit();
  }

  private rowsOf(server: LaunchServer): QuickRow[] {
    const builtin = server.ways.find((way) => way.type === 'builtin');
    const models = builtin ? server.models : [];
    return [
      ...models.map((model) => ({ key: `${server.kind}|model|${model.id}`, server, way: builtin!.id, name: model.name, model })),
      ...server.ways
        .filter((way) => way.type !== 'builtin')
        .map((way) => ({ key: `${server.kind}|way|${way.id}`, server, way: way.id, name: this.wayName(way.name, way.config), model: null })),
    ];
  }

  private loadedText({ model, ctx }: LaunchServer['loaded'], program = ''): string {
    const what = model ? [shortModelName(model), ctx ? contextLabel(ctx) : ''] : [this.language.text('runNoLoaded')];
    return [...what, program].filter(Boolean).join(' · ');
  }

  private wayName(name = '', config = false): string {
    return config ? this.language.text('engConfig') + ' ' + name : name;
  }
}
