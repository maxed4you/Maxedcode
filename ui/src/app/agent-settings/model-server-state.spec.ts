import { TestBed } from '@angular/core/testing';
import { Layout } from '../layout/layout';
import { FakeServerApi } from '../server/fake-server-api';
import { fakeServer } from '../server/fake-server';
import { ServerApi } from '../server/server-api';
import { Modals } from '../shared/modal/modals';
import { AgentSettings } from './agent-settings';
import { ModelServerState } from './model-server-state';

const DOWN = {
  down: true,
  label: 'Basalt',
  base: 'http://127.0.0.1:8080/v1',
  settings: 'C:/maxed/configs/config.json',
  configs: 'C:/maxed/configs',
  program: { kind: 'auto:basalt', label: 'Basalt' },
  again: { kind: 'auto:basalt', label: 'Basalt', way: 'builtin', model: 'C:/models/Mistral.basalt', name: '', ctx: 262144, what: 'Mistral' },
};
const OFF = { base: DOWN.base, kind: 'basalt', local: true, up: false };

function setUp(answers: Record<string, unknown>) {
  TestBed.configureTestingModule({ providers: [fakeServer(answers)] });
  return {
    state: TestBed.inject(ModelServerState),
    modals: TestBed.inject(Modals),
    server: TestBed.inject(ServerApi) as unknown as FakeServerApi,
  };
}

describe('ModelServerState', () => {
  it('a message goes when the server answers, or is not on this computer', async () => {
    expect(await setUp({ '/api/model-state': { ...OFF, up: true } }).state.ready()).toBe(true);
    TestBed.resetTestingModule();
    expect(await setUp({ '/api/model-state': { ...OFF, local: false, up: null } }).state.ready()).toBe(true);
  });

  it('off here: the message waits and the same choices as the terminal are offered', async () => {
    const { state, modals } = setUp({ '/api/model-state': OFF, '/api/model-down': DOWN });
    expect(await state.ready()).toBe(false);
    await new Promise((done) => setTimeout(done));
    const open = modals.current()!.request;
    expect(open.title).toBe('modelDown.title');
    expect(open.choices.map((c) => c.id)).toEqual(['again', 'launch', 'conn', 'folder', 'later']);
    expect(open.cancel).toBe('later'); // Esc and the cross: not now
    expect(open.choices[0].primary).toBe(true);
  });

  it('"start again" starts the same model with the same context', async () => {
    const { state, modals, server } = setUp({ '/api/model-state': OFF, '/api/model-down': DOWN, 'POST /api/launch': { job: null } });
    await state.ready();
    await new Promise((done) => setTimeout(done));
    modals.answer('again');
    await new Promise((done) => setTimeout(done));
    expect(server.posted.at(-1)).toEqual({
      path: '/api/launch',
      body: { do: 'start', kind: 'auto:basalt', way: 'builtin', model: 'C:/models/Mistral.basalt', ctx: 262144, opts: null },
    });
  });

  it('"another server" opens the connection settings', async () => {
    const { state, modals } = setUp({ '/api/model-state': OFF, '/api/model-down': DOWN });
    await state.ready();
    await new Promise((done) => setTimeout(done));
    modals.answer('conn');
    await new Promise((done) => setTimeout(done));
    const layout = TestBed.inject(Layout);
    expect([layout.settingsOpen(), layout.settingsSection()]).toEqual([true, 'conn']);
  });

  it('a server stopped or started outside the window: the settings are read again', async () => {
    const { state, server } = setUp({ '/api/model-state': OFF, '/api/settings': { effective: {}, server: { online: true, kind: 'basalt', ctx: 0 } }, '/api/efforts': {} });
    await TestBed.inject(AgentSettings).load();
    const before = server.got.filter((p) => p === '/api/settings').length;
    await state.ready().catch(() => undefined);
    expect(server.got.filter((p) => p === '/api/settings').length).toBe(before + 1);
  });
});
