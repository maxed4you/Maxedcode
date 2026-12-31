import { ComponentFixture, TestBed } from '@angular/core/testing';
import { FakeServerApi } from '../../server/fake-server-api';
import { fakeServer } from '../../server/fake-server';
import { ServerApi } from '../../server/server-api';
import { Launcher } from '../launcher';
import { StartSettings } from './start-settings';

describe('StartSettings', () => {
  let fixture: ComponentFixture<StartSettings>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [StartSettings],
      providers: [fakeServer({ 'POST /api/launch': { servers: [] } })],
    }).compileComponents();

    fixture = TestBed.createComponent(StartSettings);
    fixture.componentRef.setInput('server', { kind: 'ollama', label: 'Ollama', installed: true, running: true, base: 'http://127.0.0.1:11434/v1', loaded: {}, ways: [{ id: 'builtin', type: 'builtin', source: 'builtin' }], models: [{ id: 'qwen3', name: 'qwen3', pick_ctx: 32768 }], options: [], opts: {}, last_way: '', last_model: null });
    fixture.componentRef.setInput('chosen', { way: 'builtin', wayObject: { id: 'builtin', type: 'builtin', source: 'builtin' }, model: { id: 'qwen3', name: 'qwen3' }, ctx: 32768, opts: {} });
    await fixture.whenStable();
  });

  it('offers the contexts, the chosen one on, and keeps the one clicked as a number', () => {
    const chips = [...fixture.nativeElement.querySelectorAll('mx-choice-bar button')] as HTMLButtonElement[];
    expect(chips.map((chip) => chip.textContent?.trim())).toEqual(['16K', '32K', '64K']);
    expect(chips[1].getAttribute('aria-checked')).toBe('true');
    chips[2].click();
    expect(TestBed.inject(Launcher).picks()['ollama'].ctx).toBe(65536);
  });

  it('a model without an MTP head shows no MTP switch', () => {
    expect(fixture.nativeElement.querySelector('.mtp')).toBeNull();
  });

  it('a model that can answer without thinking shows a Reasoning switch, kept in models.json', async () => {
    expect(fixture.nativeElement.querySelector('.think')).toBeNull();
    const model = { id: 'qwen4', name: 'Qwen4', reasoning: true, think: true };
    fixture.componentRef.setInput('chosen', { way: 'builtin', wayObject: { id: 'builtin', type: 'builtin', source: 'builtin' }, model, ctx: 32768, opts: {} });
    await fixture.whenStable();
    (fixture.nativeElement.querySelector('.think mx-toggle-switch button, .think mx-toggle-switch input') as HTMLElement).click();
    await fixture.whenStable();
    const server = TestBed.inject(ServerApi) as unknown as FakeServerApi;
    expect(server.posted.at(-1)).toEqual({ path: '/api/launch', body: { do: 'think', kind: 'ollama', model: 'qwen4', on: false } });
    expect(server.got).toContain('/api/efforts');
  });

  it('a model with an MTP head shows its switch and file, and the switch is kept in models.json', async () => {
    const mtp = 'C:\\models\\mtp-Qwen3.8-Flash-Next-Q8_0.gguf';
    const model = { id: 'C:\\models\\Qwen3.8-UD-Q4_K_XL-00001-of-00004.gguf', name: 'Qwen3.8', import: true, mtp, use_mtp: true };
    fixture.componentRef.setInput('chosen', { way: 'builtin', wayObject: { id: 'builtin', type: 'builtin', source: 'builtin' }, model, ctx: 32768, opts: {} });
    await fixture.whenStable();
    const row = fixture.nativeElement.querySelector('.mtp') as HTMLElement;
    expect(row.querySelector('.sub')?.textContent).toContain('runMtpSub');
    (row.querySelector('mx-toggle-switch button, mx-toggle-switch input') as HTMLElement).click();
    await fixture.whenStable();
    const server = TestBed.inject(ServerApi) as unknown as FakeServerApi;
    expect(server.posted.at(-1)).toEqual({ path: '/api/launch', body: { do: 'mtp', kind: 'ollama', model: model.id, on: false } });
  });
});
