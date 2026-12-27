import { TestBed } from '@angular/core/testing';
import { ChatSummary } from '../../chats/interfaces/chat-summary';
import { Chats } from '../../chats/chats';
import { Language } from '../../language/language';
import { Projects } from '../../projects/projects';
import { fakeServer } from '../../server/fake-server';
import { WindowSettings } from '../../window-settings/window-settings';
import { ProjectList } from './project-list';

const WORKSPACE = 'C:\\u\\.maxedcode\\chats';
const APP = 'D:\\work\\app';

function chat(id: string, cwd: string, ts: number): ChatSummary {
  return { id, cwd, title: 'chat ' + id, ts, project: '', running: false };
}

const SESSIONS = [
  ...Array.from({ length: 12 }, (_, n) => chat('a' + n, APP, 1000 - n)),
  chat('w1', WORKSPACE + '\\w1', 500),
];

describe('ProjectList', () => {
  async function render(settings: Record<string, unknown> = {}) {
    localStorage.clear();
    TestBed.configureTestingModule({
      providers: [
        fakeServer({
          '/api/info': { home: 'C:\\u', workspace: WORKSPACE, gone: [] },
          '/api/app-config': settings,
          '/api/sessions': SESSIONS,
          '/api/texts': {
            lang: 'en',
            texts: { noProject: 'Chats without a project', moreChats: 'More {n}', inText: 'In the text', moveSameProject: 'Same project only' },
            languages: [],
          },
        }),
      ],
    });
    await TestBed.inject(WindowSettings).load();
    await TestBed.inject(Language).use('en');
    await TestBed.inject(Projects).load();
    await TestBed.inject(Chats).load();
    const fixture = TestBed.createComponent(ProjectList);
    await fixture.whenStable();
    return fixture;
  }

  function texts(fixture: { nativeElement: HTMLElement }, selector: string): string[] {
    return Array.from(fixture.nativeElement.querySelectorAll(selector)).map((node) => (node as HTMLElement).textContent!.trim());
  }

  it('shows each project, the current one open with its newest ten chats and "More"', async () => {
    const fixture = await render({ folders: [APP] });
    TestBed.inject(Projects).setFolder(APP);
    await fixture.whenStable();
    expect(texts(fixture, '.folder-row .name')).toEqual(['Chats without a project', 'app']);
    expect(texts(fixture, '.chat .name').length).toBe(10);
    expect(texts(fixture, '.chat.more')).toEqual(['More 2']);
    (fixture.nativeElement.querySelector('.chat.more') as HTMLElement).click();
    await fixture.whenStable();
    expect(texts(fixture, '.chat .name').length).toBe(12);
  });

  it('a click closes and opens a project', async () => {
    const fixture = await render({ folders: [APP] });
    const workspaceRow = fixture.nativeElement.querySelector('.folder-row') as HTMLElement;
    expect(workspaceRow.classList).toContain('open');
    workspaceRow.click();
    await fixture.whenStable();
    expect((fixture.nativeElement.querySelector('.folder-row') as HTMLElement).classList).not.toContain('open');
  });

  it('searching opens every project with a matching chat and hides the others', async () => {
    const fixture = await render({ folders: [APP] });
    fixture.componentRef.setInput('filter', 'chat w1');
    await fixture.whenStable();
    expect(texts(fixture, '.folder-row .name')).toEqual(['Chats without a project']);
    expect(texts(fixture, '.chat .name')).toEqual(['chat w1']);
  });

  it('chats of a folder the user made are listed under it', async () => {
    const fixture = await render({
      folders: [APP],
      chatFolders: { 'd:\\work\\app': [{ id: 'g1', name: 'Bugs' }] },
      chatFolderOf: { a0: 'g1', a1: 'g1' },
    });
    TestBed.inject(Projects).setFolder(APP);
    await fixture.whenStable();
    expect(texts(fixture, '.group-row .name')).toEqual(['Bugs']);
    expect(texts(fixture, '.group-row .count')).toEqual(['2']);
    expect(texts(fixture, '.chat .name')).not.toContain('chat a0');       // the folder is closed
  });
});
