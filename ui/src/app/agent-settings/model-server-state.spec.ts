import { TestBed } from '@angular/core/testing';
import { Layout } from '../layout/layout';
import { FakeServerApi } from '../server/fake-server-api';
import { fakeServer } from '../server/fake-server';
import { ServerApi } from '../server/server-api';
import { DialogData } from '../shared/modal/interfaces/dialog-data';
import { ModalService } from '../shared/modal/modal';
import { AgentSettings } from './agent-settings';
import { ModelServerState } from './model-server-state';

const DOWN = {
  down: true,
  label: 'Basalt',
  base: 'http://127.0.0.1:8080/v1',
  settings: 'C:/maxedcode/configs/connection.json',
  configs: 'C:/maxedcode/configs',
  program: { kind: 'auto:basalt', label: 'Basalt' },
  again: { kind: 'auto:basalt', label: 'Basalt', way: 'builtin', model: 'C:/models/Mistral.basalt', name: '', ctx: 262144, what: 'Mistral' },
};
const OFF = { base: DOWN.base, kind: 'basalt', local: true, up: false };

/** The dialog as a stand-in: it keeps what was asked and answers with the button whose result is `pick`. */
class FakeModal {
  asked: DialogData | null = null;
  times = 0;
  pick = 'later';

  openModal(data: DialogData): Promise<unknown> {
    this.asked = data;
    this.times++;
    const button = data.buttons.find((b) => b.action('') === this.pick);
    return Promise.resolve(button?.action(''));
  }
}

function setUp(answers: Record<string, unknown>, pick = 'later') {
  const modal = new FakeModal();
  modal.pick = pick;
  TestBed.configureTestingModule({ providers: [fakeServer(answers), { provide: ModalService, useValue: modal }] });
  return {
    state: TestBed.inject(ModelServerState),
    modal,
    server: TestBed.inject(ServerApi) as unknown as FakeServerApi,
  };
}

describe('ModelServerState', () => {
  it('a message goes when the server answers, or is not on this computer', async () => {
    expect(await setUp({ '/api/model-state': { ...OFF, up: true } }).state.ready(() => undefined)).toBe(true);
    TestBed.resetTestingModule();
    expect(await setUp({ '/api/model-state': { ...OFF, local: false, up: null } }).state.ready(() => undefined)).toBe(true);
  });

  it('off here: the message waits and the same choices as the terminal are offered', async () => {
    const { state, modal } = setUp({ '/api/model-state': OFF, '/api/model-down': DOWN });
    expect(await state.ready(() => undefined)).toBe(false);
    await new Promise((done) => setTimeout(done));
    const asked = modal.asked!;
    expect(asked.title).toBe('modelDown.title');
    expect(asked.buttons.map((b) => b.action(''))).toEqual(['again', 'launch', 'conn', 'folder', 'later']);
    expect(asked.buttons[0].kind).toBe('main');
  });

  it('Send pressed again while it is looked up: one question, not one over the other', async () => {
    const { state, modal, server } = setUp({ '/api/model-state': OFF, '/api/model-down': DOWN });
    await Promise.all([state.ready(() => undefined), state.ready(() => undefined), state.ready(() => undefined)]);
    await new Promise((done) => setTimeout(done));
    expect(modal.times).toBe(1);
    expect(server.got.filter((p) => p === '/api/model-down').length).toBe(1);
  });

  it('"start again" starts the same model with the same context', async () => {
    const { state, server } = setUp({ '/api/model-state': OFF, '/api/model-down': DOWN, 'POST /api/launch': { job: null } }, 'again');
    await state.ready(() => undefined);
    await new Promise((done) => setTimeout(done));
    expect(server.posted.at(-1)).toEqual({
      path: '/api/launch',
      body: { do: 'start', kind: 'auto:basalt', way: 'builtin', model: 'C:/models/Mistral.basalt', ctx: 262144, opts: null },
    });
  });

  it('the message goes by itself once the started model is ready', async () => {
    const running = { do: 'start', kind: 'auto:basalt', lines: [], secs: 1, result: null };
    const { state } = setUp(
      {
        '/api/model-state': OFF,
        '/api/model-down': DOWN,
        'POST /api/launch': { job: running },
        '/api/launch?job=1': { job: { ...running, result: { ok: true } } },
        '/api/launch': { servers: [], recent: [], ours: null, last: '', searched: true, job: null },
      },
      'again',
    );
    let sent = 0;
    expect(await state.ready(() => sent++)).toBe(false);
    await new Promise((done) => setTimeout(done));
    expect(await state.ready(() => sent++)).toBe(false); // still loading: the last message waits
    expect(sent).toBe(0);
    await new Promise((done) => setTimeout(done, 1300));
    expect(sent).toBe(1);
  });

  it('"another server" opens the connection settings', async () => {
    const { state } = setUp({ '/api/model-state': OFF, '/api/model-down': DOWN }, 'conn');
    await state.ready(() => undefined);
    await new Promise((done) => setTimeout(done));
    const layout = TestBed.inject(Layout);
    expect([layout.settingsOpen(), layout.settingsSection()]).toEqual([true, 'conn']);
  });

  it('a server stopped or started outside the window: the settings are read again', async () => {
    const { state, server } = setUp({ '/api/model-state': OFF, '/api/settings': { effective: {}, server: { online: true, kind: 'basalt', ctx: 0 } }, '/api/efforts': {} });
    await TestBed.inject(AgentSettings).load();
    const before = server.got.filter((p) => p === '/api/settings').length;
    await state.ready(() => undefined).catch(() => undefined);
    expect(server.got.filter((p) => p === '/api/settings').length).toBe(before + 1);
  });

  it('the window opened while the model loads: its context is read once the server tells it', async () => {
    const answers: Record<string, unknown> = {
      '/api/model-state': { ...OFF, up: true, ctx: 0 },
      '/api/settings': { effective: { model: 'm' }, server: { online: true, kind: 'basalt', ctx: 65536 } },
      '/api/efforts': {},
    };
    const { state, server } = setUp(answers);
    const settings = TestBed.inject(AgentSettings);
    await settings.load();
    const reads = () => server.got.filter((p) => p === '/api/settings').length;
    const before = reads();
    await state.ready(() => undefined);
    expect(reads()).toBe(before);
    answers['/api/model-state'] = { ...OFF, up: true, ctx: 131072 };
    answers['/api/settings'] = { effective: { model: 'm' }, server: { online: true, kind: 'basalt', ctx: 131072 } };
    await state.ready(() => undefined);
    await state.ready(() => undefined);
    expect([reads(), settings.contextSize()]).toEqual([before + 1, 131072]);
  });

  it('the model named after the context: the settings are read again, once', async () => {
    const answers: Record<string, unknown> = {
      '/api/model-state': { ...OFF, up: true, ctx: 131072, model: '' },
      '/api/settings': { effective: { model: 'local' }, server: { online: true, kind: 'basalt', ctx: 131072 } },
      '/api/efforts': {},
    };
    const { state, server } = setUp(answers);
    const settings = TestBed.inject(AgentSettings);
    await settings.load();
    const reads = () => server.got.filter((p) => p === '/api/settings').length;
    const before = reads();
    await state.ready(() => undefined);
    expect(reads()).toBe(before);
    answers['/api/model-state'] = { ...OFF, up: true, ctx: 131072, model: 'glimmer' };
    answers['/api/settings'] = { effective: { model: 'glimmer' }, server: { online: true, kind: 'basalt', ctx: 131072 } };
    await state.ready(() => undefined);
    await state.ready(() => undefined);
    expect([reads(), settings.model()]).toEqual([before + 1, 'glimmer']);
  });
});
