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
  settings: 'C:/maxed/configs/connection.json',
  configs: 'C:/maxed/configs',
  program: { kind: 'auto:basalt', label: 'Basalt' },
  again: { kind: 'auto:basalt', label: 'Basalt', way: 'builtin', model: 'C:/models/Mistral.basalt', name: '', ctx: 262144, what: 'Mistral' },
};
const OFF = { base: DOWN.base, kind: 'basalt', local: true, up: false };

/** The dialog as a stand-in: it keeps what was asked and answers with the button whose result is `pick`. */
class FakeModal {
  asked: DialogData | null = null;
  pick = 'later';

  openModal(data: DialogData): Promise<unknown> {
    this.asked = data;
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
    expect(await setUp({ '/api/model-state': { ...OFF, up: true } }).state.ready()).toBe(true);
    TestBed.resetTestingModule();
    expect(await setUp({ '/api/model-state': { ...OFF, local: false, up: null } }).state.ready()).toBe(true);
  });

  it('off here: the message waits and the same choices as the terminal are offered', async () => {
    const { state, modal } = setUp({ '/api/model-state': OFF, '/api/model-down': DOWN });
    expect(await state.ready()).toBe(false);
    await new Promise((done) => setTimeout(done));
    const asked = modal.asked!;
    expect(asked.title).toBe('modelDown.title');
    expect(asked.buttons.map((b) => b.action(''))).toEqual(['again', 'launch', 'conn', 'folder', 'later']);
    expect(asked.buttons[0].kind).toBe('main');
  });

  it('"start again" starts the same model with the same context', async () => {
    const { state, server } = setUp({ '/api/model-state': OFF, '/api/model-down': DOWN, 'POST /api/launch': { job: null } }, 'again');
    await state.ready();
    await new Promise((done) => setTimeout(done));
    expect(server.posted.at(-1)).toEqual({
      path: '/api/launch',
      body: { do: 'start', kind: 'auto:basalt', way: 'builtin', model: 'C:/models/Mistral.basalt', ctx: 262144, opts: null },
    });
  });

  it('"another server" opens the connection settings', async () => {
    const { state } = setUp({ '/api/model-state': OFF, '/api/model-down': DOWN }, 'conn');
    await state.ready();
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
