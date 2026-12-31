import { LaunchServer } from './interfaces/launch-server';
import { recentStart } from './recent-start';

describe('recentStart', () => {
  const servers = [{ kind: 'llamacpp', opts: { kv: 'q8_0' } }] as unknown as LaunchServer[];

  it('a model starts with its context and the settings of its program', () => {
    const start = recentStart({ kind: 'llamacpp', label: 'llama.cpp', way: 'builtin', model: 'D:\\models\\Qwen4-35B.gguf', ctx: 65536 }, servers);
    expect(start).toEqual({
      kind: 'llamacpp',
      label: 'llama.cpp',
      name: 'Qwen4-35B',
      way: 'builtin',
      model: 'D:\\models\\Qwen4-35B.gguf',
      ctx: 65536,
      opts: { kv: 'q8_0' },
    });
  });

  it('an own way carries its own settings and is called by its name', () => {
    const start = recentStart({ kind: 'llamacpp', label: 'llama.cpp', way: 'own-1', name: 'My 64K start' }, servers);
    expect([start.name, start.opts]).toEqual(['My 64K start', null]);
  });
});
