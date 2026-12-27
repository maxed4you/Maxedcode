import { fakeServer } from '../app/server/fake-server';

/**
 * What every unit test gets (angular.json -> test -> providersFile): a stand-in for the maxedcode server that answers
 * what the window asks while it starts. A test that needs other answers gives its own fakeServer(...).
 */
export default [
  fakeServer({
    '/api/texts': { lang: 'en', texts: {}, languages: [{ code: 'en', name: 'English' }] },
    '/api/app-config': {},
    '/api/info': { home: 'C:\\u', workspace: 'C:\\u\\.maxedcode\\chats', gone: [] },
    '/api/sessions': [],
    '/api/settings': { values: {}, effective: { model: 'qwen3', effort: 'medium' }, server: { online: false, models: [], ctx: 32768, kind: '' } },
    '/api/efforts': { efforts: ['off', 'low', 'medium', 'high'] },
    '/api/update': { version: '1.0.0', latest: '', ready: '', newer: false, installed: false, auto: true, error: '' },
    '/api/cli': { cwd: '', skills: [], commands: [], agents: [], tools: [], mcp: [], hooks: [], rules: { allow: [], deny: [], ask: [] }, memory: [], files: {}, agent_timeout: null, agent_out: null },
    '/api/apps': ['explorer'],
  }),
];
