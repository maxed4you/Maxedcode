import { TestBed } from '@angular/core/testing';
import { Language } from '../../language/language';
import { FakeServerApi } from '../../server/fake-server-api';
import { fakeServer } from '../../server/fake-server';
import { ServerApi } from '../../server/server-api';
import { ServerError } from '../../server/server-error';
import { WindowSettings } from '../../window-settings/window-settings';
import { ChatSession } from './chat-session';
import { OpenChats } from './open-chats';
import { Turns } from './turns';

const NAMED = [
  { type: 'session', id: 'app-7', cwd: 'C:\\work' },
  { type: 'assistant', message: { content: 'Done.' }, usage: { prompt_tokens: 10 } },
  { type: 'result', result: 'Done.' },
  { type: 'exit', code: 0 },
];

async function setUp(answers: Record<string, unknown> = {}, streams: Record<string, unknown[] | Error> = {}) {
  localStorage.clear();
  TestBed.configureTestingModule({
    providers: [
      fakeServer(
        {
          '/api/app-config': {},
          '/api/sessions': [],
          '/api/texts': { lang: 'en', texts: {}, languages: [] },
          ...answers,
        },
        streams,
      ),
    ],
  });
  await TestBed.inject(WindowSettings).load();
  await TestBed.inject(Language).use('en');
  const session = new ChatSession('new:1', null, 'C:\\work', '');
  TestBed.inject(OpenChats).current.set(session);
  return { session, turns: TestBed.inject(Turns), server: TestBed.inject(ServerApi) as unknown as FakeServerApi };
}

const settled = () => new Promise((done) => setTimeout(done, 0));

describe('Turns', () => {
  it('sends the message with the chat\'s mode and effort, and follows its answer to the end', async () => {
    const { session, turns, server } = await setUp({}, { '/api/turn': NAMED });
    session.mode.set('auto');
    session.effort.set('high');
    turns.run(session, 'Fix the bug');
    expect(session.running()).toBe(true);
    await settled();
    expect(server.posted[0]).toEqual({
      path: '/api/turn',
      body: { session: null, cwd: 'C:\\work', prompt: 'Fix the bug', mode: 'auto', effort: 'high' },
    });
    expect(session.running()).toBe(false);
    expect(session.id()).toBe('app-7');
    expect(session.title()).toBe('Fix the bug');
    expect(session.entries().map((entry) => entry.kind)).toEqual(['user', 'answer']);
    const answer = session.entries()[1];
    expect(answer.kind === 'answer' && answer.answer.phase()).toBe('done');
  });

  it('a queued message goes as the next turn', async () => {
    const { session, turns, server } = await setUp({}, { '/api/turn': NAMED });
    turns.run(session, 'first');
    turns.queueAfter(session, { text: 'second' });
    await settled();
    await settled();
    const prompts = server.posted.filter((p) => p.path === '/api/turn').map((p) => (p.body as { prompt: string }).prompt);
    expect(prompts).toEqual(['first', 'second']);
    expect(session.queue()).toEqual([]);
  });

  it('a message during a turn goes into it; a turn that has just ended runs it instead', async () => {
    const { session, turns, server } = await setUp({ 'POST /api/steer': { idle: true } }, { '/api/turn': NAMED });
    session.id.set('app-7');
    session.running.set(true);
    await turns.steer(session, { text: 'also X' });
    expect(server.posted[0]).toEqual({ path: '/api/steer', body: { session: 'app-7', text: 'also X', shown: null } });
    expect(session.queue()).toEqual([{ text: 'also X' }]); // still running here: it waits for the turn's end
  });

  it('a message for a chat the server has not named waits, then goes in when it is named', async () => {
    const { session, turns, server } = await setUp({ 'POST /api/steer': { queued: true, id: 's1' } }, { '/api/turn': NAMED });
    turns.run(session, 'first');
    await turns.steer(session, { text: 'early' });
    await settled();
    expect(server.posted.some((p) => p.path === '/api/steer' && (p.body as { text: string }).text === 'early')).toBe(true);
  });

  it('a turn that ended while the window was away: the saved chat is drawn', async () => {
    const saved = { id: 'app-7', cwd: 'C:\\work', items: [{ role: 'user', text: 'q' }, { role: 'assistant', text: 'a' }] };
    const { session, turns } = await setUp({ '/api/session': saved }, { '/api/watch': new ServerError(404, 'gone') });
    session.id.set('app-7');
    turns.resume(session, 'q', 1000);
    await settled();
    await settled();
    expect(session.running()).toBe(false);
    expect(session.entries().map((entry) => entry.kind)).toEqual(['user', 'answer']);
  });
});
