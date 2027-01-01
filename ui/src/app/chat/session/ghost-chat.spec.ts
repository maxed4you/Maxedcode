import { TestBed } from '@angular/core/testing';
import { settled } from '../../../testing/settled';
import { Chats } from '../../chats/chats';
import { Notifier } from '../../notifications/notifier';
import { FakeServerApi } from '../../server/fake-server-api';
import { fakeServer } from '../../server/fake-server';
import { ServerApi } from '../../server/server-api';
import { ModalService } from '../../shared/modal/modal';
import { Drafts } from '../composer/drafts';
import { ChatSessions } from './chat-sessions';
import { OpenChats } from './open-chats';
import { Seats } from './seats';
import { Turns } from './turns';

const ID = 'ghost-20270101-120000';
const row = { id: ID, title: 'secret plan', ts: 1, cwd: 'C:\\g', project: 'g', running: false, ghost: true };

describe('A temporary chat', () => {
  let chatSessions: ChatSessions;
  let openChats: OpenChats;
  let server: FakeServerApi;
  const stored = () => JSON.stringify({ ...localStorage }) + JSON.stringify({ ...sessionStorage });

  function setUp(answer: unknown = { id: ID }): void {
    localStorage.clear();
    sessionStorage.clear();
    TestBed.configureTestingModule({
      providers: [
        fakeServer(
          { '/api/sessions': [row], 'POST /api/ghost': answer },
          { '/api/turn': [{ type: 'session', id: ID, cwd: 'C:\\g' }, { type: 'result', result: 'secret answer' }, { type: 'exit', code: 0 }] },
        ),
      ],
    });
    chatSessions = TestBed.inject(ChatSessions);
    openChats = TestBed.inject(OpenChats);
    server = TestBed.inject(ServerApi) as unknown as FakeServerApi;
  }

  it('takes what is typed along, and leaves nothing of itself in the window’s memory', async () => {
    setUp();
    const drafts = TestBed.inject(Drafts);
    const notify = vi.spyOn(TestBed.inject(Notifier), 'notify');
    drafts.change(openChats.current(), { text: 'secret plan' });
    expect(stored()).toContain('secret');
    await chatSessions.toggleGhost();
    const ghost = openChats.current();
    expect([ghost.ghost, ghost.isEmpty(), drafts.of(ghost)().text]).toEqual([ID, true, 'secret plan']);
    expect(stored()).not.toContain('secret');

    TestBed.inject(Seats).setMode(ghost, 'auto');
    TestBed.inject(Turns).run(ghost, 'secret plan');
    await settled();
    expect(server.posted.find((one) => one.path === '/api/turn')?.body).toMatchObject({ session: null, ghost: ID });
    drafts.change(ghost, { text: 'secret more' });
    chatSessions.startNew();
    TestBed.inject(Chats).markUnseen(ID);
    expect(stored()).not.toContain('secret');
    expect(stored()).not.toContain('ghost-');
    expect(JSON.stringify(notify.mock.calls)).not.toContain('secret');

    await chatSessions.open(row); // it comes back as it was left
    expect([openChats.current() === ghost, drafts.of(ghost)().text]).toEqual([true, 'secret more']);
  });

  it('pressed again before the first message goes back to an ordinary chat', async () => {
    setUp();
    await chatSessions.toggleGhost();
    await chatSessions.toggleGhost();
    expect(openChats.current().ghost).toBe('');
    expect(server.posted).toContainEqual({ path: '/api/delete', body: { session: ID } });
  });

  it('never starts an ordinary chat when the server gives none', async () => {
    setUp(new Error('off'));
    const before = openChats.current();
    await chatSessions.toggleGhost();
    expect(openChats.current()).toBe(before);
  });

  it('works in the folder picked on its start screen', async () => {
    setUp();
    await chatSessions.toggleGhost();
    chatSessions.startIn('D:\\secret project');
    expect([openChats.current().ghost, openChats.current().cwd()]).toEqual([ID, 'D:\\secret project']);
    expect(stored()).not.toContain('secret');
  });

  it('is forgotten when it is closed', async () => {
    setUp();
    vi.spyOn(TestBed.inject(ModalService), 'confirm').mockResolvedValue(true);
    await chatSessions.open(row).catch(() => undefined);
    await chatSessions.remove(row);
    expect(openChats.kept(ID)).toBeUndefined();
    expect(openChats.current().ghost).toBe('');
  });
});
