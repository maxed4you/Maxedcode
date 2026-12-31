import { ComponentFixture, TestBed } from '@angular/core/testing';
import { settled } from '../../../testing/settled';
import { fakeServer } from '../../server/fake-server';
import { StartRequest } from '../interfaces/start-request';
import { Launcher } from '../launcher';
import { StartQuestion } from '../start-question';
import { QuickStart } from './quick-start';

const program = (kind: string, label: string, more: object) => ({
  kind, label, installed: true, running: false, base: '', loaded: {}, ways: [{ id: 'builtin', type: 'builtin', source: 'builtin' }], models: [], options: [], opts: {}, last_way: '', last_model: null, ...more,
});
const GLIMMER = { id: 'g', name: 'Glimmer', ctxs: [65536, 131072], pick_ctx: 131072, loaded: true };
const QWEN = { id: 'q', name: 'Qwen4-35B', ctxs: [65536, 131072], pick_ctx: 65536 };
const SERVERS = [
  program('ollama', 'Ollama', { installed: false, ways: [] }),
  program('llamacpp', 'llama.cpp', { models: [{ id: 'm', name: 'Mistral' }] }),
  program('eng:basalt', 'Basalt', {
    running: true,
    loaded: { model: 'Glimmer', ctx: 131072 },
    models: [GLIMMER, QWEN],
    opts: { kv: 'q8' },
    ways: [{ id: 'builtin', type: 'builtin', source: 'builtin' }, { id: 'vision', type: 'script', source: 'found', name: 'vision' }],
  }),
];

describe('QuickStart', () => {
  let fixture: ComponentFixture<QuickStart>;
  let page: HTMLElement;
  let asked: StartRequest[];
  let closed: number;
  let agree: boolean;

  const row = (name: string) => [...page.querySelectorAll<HTMLButtonElement>('.row')].find((r) => r.textContent?.includes(name))!;
  const startButton = () => page.querySelector<HTMLButtonElement>('.foot .btn');

  beforeEach(async () => {
    const recent = [{ kind: 'eng:basalt', label: 'Basalt', way: 'builtin', model: 'D:\\Nano.basalt', ctx: 65536 }];
    await TestBed.configureTestingModule({
      imports: [QuickStart],
      providers: [
        fakeServer({ '/api/texts': { lang: 'en', texts: {}, languages: [] }, '/api/launch': { servers: SERVERS, job: null, recent, ours: null, last: '', searched: true } }),
      ],
    }).compileComponents();
    asked = [];
    closed = 0;
    agree = true;
    TestBed.inject(StartQuestion).start = (request) => {
      asked.push(request);
      return Promise.resolve(agree);
    };
    fixture = TestBed.createComponent(QuickStart);
    fixture.componentInstance.started.subscribe(() => closed++);
    page = fixture.nativeElement;
    await fixture.whenStable();
    await settled();
    await fixture.whenStable();
  });

  it('shows what runs and the programs that can start something, the running one first', () => {
    expect(page.querySelector('.now .name')?.textContent).toBe('Glimmer · 128K · Basalt');
    expect(page.querySelector('.now .who')?.textContent).toBe('byHand');
    expect(page.querySelector('.now .btn')).toBeNull();
    expect([...page.querySelectorAll('h3')].map((h) => h.textContent)).toEqual(['engRecent', 'Basalt', 'llama.cpp']);
    expect(startButton()).toBeNull();
  });

  it('a model started from here says so and can be turned off', async () => {
    const launcher = TestBed.inject(Launcher);
    launcher.data.update((data) => ({ ...data!, servers: data!.servers.map((s) => (s.running ? { ...s, by_app: true, base: 'http://127.0.0.1:8080/v1' } : s)) }));
    const off: string[] = [];
    TestBed.inject(StartQuestion).turnOff = async (base) => void off.push(base);
    await fixture.whenStable();
    expect(page.querySelector('.now .who')?.textContent).toBe('start.fromHere');
    page.querySelector<HTMLButtonElement>('.now .btn')!.click();
    expect(off).toEqual(['http://127.0.0.1:8080/v1']);
  });

  it('a model picked shows its contexts; Start asks with the one chosen', async () => {
    row('Qwen4-35B').click();
    await fixture.whenStable();
    page.querySelectorAll<HTMLButtonElement>('mx-choice-bar button')[1].click();
    await fixture.whenStable();
    startButton()!.click();
    await fixture.whenStable();
    expect(asked[0]).toEqual({ kind: 'eng:basalt', label: 'Basalt', name: 'Qwen4-35B', way: 'builtin', model: 'q', ctx: 131072, opts: { kv: 'q8' } });
    expect(closed).toBe(1);
  });

  it('the model that runs already is not started again, unless with another context', async () => {
    page.querySelector<HTMLButtonElement>('.row.pick')!.click();
    await fixture.whenStable();
    expect(startButton()!.disabled).toBe(true);
    page.querySelectorAll<HTMLButtonElement>('mx-choice-bar button')[0].click();
    await fixture.whenStable();
    expect(startButton()!.disabled).toBe(false);
  });

  it('an own way has no context to choose', async () => {
    row('vision').click();
    await fixture.whenStable();
    expect(page.querySelector('mx-choice-bar')).toBeNull();
    startButton()!.click();
    expect(asked[0]).toMatchObject({ way: 'vision', name: 'vision', ctx: null, opts: null });
  });

  it('a recent start asks at once and stays open when the answer is no', async () => {
    agree = false;
    row('Nano').click();
    await fixture.whenStable();
    expect(asked[0]).toMatchObject({ name: 'Nano', ctx: 65536, model: 'D:\\Nano.basalt' });
    expect(closed).toBe(0);
  });
});
