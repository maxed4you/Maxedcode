import { TestBed } from '@angular/core/testing';
import { settled } from '../../../testing/settled';
import { Language } from '../../language/language';
import { Layout } from '../../layout/layout';
import { fakeServer } from '../../server/fake-server';
import { Toasts } from '../../shared/toast/toasts';
import { WindowSettings } from '../../window-settings/window-settings';
import { ChatSession } from '../session/chat-session';
import { OpenChats } from '../session/open-chats';
import { Commands } from './commands';
import { TurnCommands } from './turn-commands';

/** Every command of the terminal (CMDS in agent/maxedcode/turn/state.py) and its other names. */
const TERMINAL =
  'new compact context search copy effort sampling btw history model server local settings cloud mcp plan act run auto help ' +
  'undo redo sessions models editor paths allow deny permissions quit memory init cache voice skill commands agents rewind ' +
  'resume save hooks tools ask clear exit temp topk config';

async function setUp() {
  localStorage.clear();
  TestBed.configureTestingModule({
    providers: [
      fakeServer({
        '/api/app-config': {},
        '/api/sessions': [],
        '/api/texts': { lang: 'en', texts: { cmdPathsCards: { en: 'always a card' } }, languages: [] },
      }),
    ],
  });
  await TestBed.inject(WindowSettings).load();
  await TestBed.inject(Language).use('en');
  const session = new ChatSession('new:1', null, 'C:\\work', '');
  TestBed.inject(OpenChats).current.set(session);
  return { session, commands: TestBed.inject(Commands), layout: TestBed.inject(Layout) };
}

describe('Commands', () => {
  it('no command of the terminal goes to the model as a message', async () => {
    const { session, commands } = await setUp();
    const turnCommands = TestBed.inject(TurnCommands);
    const unknown = TERMINAL.split(' ').filter((name) => !turnCommands.startsTurn('/' + name) && !commands.handle(session, '/' + name));
    await settled();
    expect(unknown).toEqual([]);
  });

  it('/voice opens its settings, /paths says why it is not needed', async () => {
    const { session, commands, layout } = await setUp();
    const open = vi.spyOn(layout, 'openSettings');
    const say = vi.spyOn(TestBed.inject(Toasts), 'show');
    expect(commands.handle(session, '/voice')).toBe(true);
    expect(open).toHaveBeenCalledWith('voice');
    expect(commands.handle(session, '/computer on')).toBe(true);
    expect(open).toHaveBeenCalledWith('cli', 'desktop');
    expect(commands.handle(session, '/paths off')).toBe(true);
    expect(say).toHaveBeenCalledTimes(1);
  });

  it('a word that is no command stays a message', async () => {
    const { session, commands } = await setUp();
    expect(commands.handle(session, '/nothing-like-it')).toBe(false);
  });
});
