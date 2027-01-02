import { TestBed } from '@angular/core/testing';
import { settled } from '../../testing/settled';
import { AgentSettings } from '../agent-settings/agent-settings';
import { Chats } from '../chats/chats';
import { ChatSummary } from '../chats/interfaces/chat-summary';
import { Language } from '../language/language';
import { FakeServerApi } from '../server/fake-server-api';
import { ServerApi } from '../server/server-api';
import { DialogData } from '../shared/modal/interfaces/dialog-data';
import { ModalService } from '../shared/modal/modal';
import { BeforeStart } from './interfaces/before-start';
import { StartQuestion } from './start-question';

const REQUEST = { kind: 'auto:basalt', label: 'Basalt', name: 'Qwen4-35B', way: 'builtin', model: 'D:\\q.basalt', ctx: 131072, opts: {} };
const BY_HAND = { kind: 'auto:basalt', label: 'Basalt', model: 'Glimmer', ctx: 262144, base: 'http://127.0.0.1:8080/v1', by_app: false, ends: false };
const TEXTS = { 'start.ask': 'Start {what}?', 'start.now': 'Running now:', 'start.cutsAnswer': 'cuts the answer', byHand: 'started by hand',
  'start.fit': 'needs {weights} + {context}', 'start.fitModel': 'needs {weights}', 'start.fitFree': 'free {graphics}, {memory}' };

describe('StartQuestion', () => {
  let asked: DialogData[];
  let server: FakeServerApi;

  /** Starts with `before` as what runs; the dialog's button of this name is pressed ('' = the dialog is left). */
  async function start(before: BeforeStart | undefined, press: string): Promise<boolean> {
    server = new FakeServerApi({ '/api/texts': { lang: 'en', texts: TEXTS, languages: [] }, 'POST /api/launch': { before, job: null } });
    TestBed.configureTestingModule({ providers: [{ provide: ServerApi, useValue: server }] });
    await TestBed.inject(Language).use('en');
    asked = [];
    TestBed.inject(ModalService).openModal = <R>(data: DialogData) => {
      asked.push(data);
      return Promise.resolve(data.buttons.find((button) => button.name === press)?.action('') as R | undefined);
    };
    return TestBed.inject(StartQuestion).start(REQUEST);
  }
  const started = () => server.posted.map((p) => p.body as Record<string, unknown>).filter((body) => body['do'] === 'start');

  it('asks even when nothing runs, and leaving the question starts nothing', async () => {
    expect(await start({ running: [], beside: true }, '')).toBe(false);
    expect(asked[0].title).toBe('Start Qwen4-35B · 128K?');
    expect(started()).toEqual([]);
  });

  it('tells the memory the model needs, when it is known', async () => {
    const fit = { weights: 46.2, context: 2.7, graphics: 11.3, memory: 18.4, free: true, where: 'disk' as const };
    await start({ running: [], beside: true, fit }, 'cancel');
    expect(server.posted[0].body).toMatchObject({ do: 'before', model: 'D:\\q.basalt', ctx: 131072 });
    expect(asked[0].content).toBe('start.nothing\n\nneeds 46.2 + 2.7\nfree 11.3, 18.4\nstart.fit.disk');
    TestBed.resetTestingModule();
    await start({ running: [BY_HAND], beside: true, fit: { ...fit, context: null, graphics: null, where: '' } }, 'cancel');
    expect(asked[0].content).toMatch(/start\.both\n\nneeds 46\.2$/);
  });

  it('a model started by hand is closed only when that is chosen', async () => {
    expect(await start({ running: [BY_HAND], beside: true }, 'start.close')).toBe(true);
    expect(asked[0].content).toContain('Glimmer · 256K, Basalt, started by hand');
    expect(started()[0]).toMatchObject({ model: 'D:\\q.basalt', ctx: 131072, close: [{ kind: 'auto:basalt', base: BY_HAND.base }] });
  });

  it('or stays, with the new one beside it', async () => {
    await start({ running: [BY_HAND], beside: true }, 'start.beside');
    expect(started()[0]['close']).toEqual([]);
  });

  it('no "beside" when the start closes it anyway or needs its address', async () => {
    await start({ running: [{ ...BY_HAND, by_app: true, ends: true }], beside: true }, 'start.close');
    expect(asked[0].buttons.map((b) => b.name)).toEqual(['cancel', 'start.close']);
    expect(started()[0]['close']).toEqual([]);
    TestBed.resetTestingModule();
    await start({ running: [BY_HAND], beside: false }, 'cancel');
    expect(asked[0].buttons.map((b) => b.name)).toEqual(['cancel', 'start.close']);
    expect(started()).toEqual([]);
  });

  it('says that an answer being written would be cut off, and Enter does not close it then', async () => {
    const answer = start({ running: [BY_HAND], beside: true }, '');
    TestBed.inject(Chats).list.set([{ running: true } as ChatSummary]);
    TestBed.inject(AgentSettings).answer.set({ values: { base_url: BY_HAND.base }, effective: { base_url: BY_HAND.base } } as never);
    await answer;
    await settled();
    expect(asked[0].content).toContain('cuts the answer');
    expect(asked[0].buttons[0].kind).toBe('danger');
  });

  it('turns off only what was started from here', async () => {
    await start({ running: [], beside: true }, '');
    await TestBed.inject(StartQuestion).turnOff(BY_HAND.base);
    expect(server.posted.at(-1)!.body).toEqual({ do: 'stop', ours: true });
  });

  it('starts nothing when what runs cannot be told', async () => {
    expect(await start(undefined, 'start.close')).toBe(false);
    expect(asked).toEqual([]);
    expect(started()).toEqual([]);
  });
});
