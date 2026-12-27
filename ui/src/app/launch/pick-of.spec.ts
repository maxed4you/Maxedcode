import { LaunchServer } from './interfaces/launch-server';
import { pickOf } from './pick-of';

function server(change: Partial<LaunchServer> = {}): LaunchServer {
  return {
    kind: 'ollama', label: 'Ollama', installed: true, running: true, base: 'http://127.0.0.1:11434/v1', loaded: {},
    ways: [{ id: 'builtin', type: 'builtin', source: 'builtin' }],
    models: [
      { id: 'a', name: 'a', pick_ctx: 16384 },
      { id: 'b', name: 'b', loaded: true },
    ],
    options: [], opts: { kv: 'q8_0' }, last_way: '', last_model: null,
    ...change,
  };
}

describe('pickOf', () => {
  it('starts the way it can and the loaded model, with its context', () => {
    const chosen = pickOf(server({ loaded: { model: 'b', ctx: 65536 } }), undefined);
    expect([chosen.way, chosen.model?.id, chosen.ctx]).toEqual(['builtin', 'b', 65536]);
    expect(chosen.opts).toEqual({ kv: 'q8_0' });
  });

  it('what was chosen on the page wins', () => {
    const chosen = pickOf(server(), { model: 'a', ctx: 32768, opts: {} });
    expect([chosen.model?.id, chosen.ctx, chosen.opts]).toEqual(['a', 32768, {}]);
  });

  it('an own way goes before the program\'s own start', () => {
    const ways = [
      { id: 'builtin', type: 'builtin' as const, source: 'builtin' as const },
      { id: 'w1', type: 'script' as const, source: 'own' as const, command: 'start.bat' },
    ];
    expect(pickOf(server({ ways }), undefined).way).toBe('w1');
  });

  it('a model without a context of its own gets 32K', () => {
    expect(pickOf(server({ models: [{ id: 'c', name: 'c' }] }), undefined).ctx).toBe(32768);
  });
});
