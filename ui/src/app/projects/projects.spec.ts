import { TestBed } from '@angular/core/testing';
import { ChatSummary } from '../chats/interfaces/chat-summary';
import { Language } from '../language/language';
import { fakeServer } from '../server/fake-server';
import { WindowSettings } from '../window-settings/window-settings';
import { Projects } from './projects';

const WORKSPACE = 'C:\\Users\\u\\.maxedcode\\chats';

function chat(id: string, cwd: string, archived = false): ChatSummary {
  return { id, cwd, title: id, ts: 0, project: '', running: false, archived };
}

describe('Projects', () => {
  let projects: Projects;
  let settings: WindowSettings;

  beforeEach(async () => {
    localStorage.clear();
    TestBed.configureTestingModule({
      providers: [
        fakeServer({
          '/api/info': { home: 'C:\\Users\\u', workspace: WORKSPACE, gone: ['D:\\old'] },
          '/api/app-config': { folders: ['D:\\work\\app', 'D:\\old', 'E:\\other\\app'] },
          '/api/texts': { lang: 'en', texts: { noProject: 'Chats without a project', newGroup: 'New folder' }, languages: [] },
        }),
      ],
    });
    settings = TestBed.inject(WindowSettings);
    await settings.load();
    await TestBed.inject(Language).use('en');
    projects = TestBed.inject(Projects);
    await projects.load();
  });

  it('forgets folders that are gone and starts new chats in the chats folder', () => {
    expect(projects.folders()).toEqual(['D:\\work\\app', 'E:\\other\\app']);
    expect(projects.folder()).toBe(WORKSPACE);
  });

  it('lists the chats folder first, then the saved projects and those of the chats', () => {
    const chats = [chat('a', WORKSPACE + '\\a1'), chat('b', 'F:\\new'), chat('c', 'G:\\gone', true)];
    expect(projects.projectsOf(chats, false, false)).toEqual([WORKSPACE, 'D:\\work\\app', 'E:\\other\\app', 'F:\\new']);
    expect(projects.projectsOf(chats, true, false)).toContain('G:\\gone');
  });

  it('a chat without a project belongs to the chats folder', () => {
    expect(projects.projectOf(WORKSPACE + '\\abc')).toBe(WORKSPACE);
    expect(projects.projectOf('D:\\work\\app')).toBe('D:\\work\\app');
  });

  it('names two projects with the same folder name by their parent too, and keeps the user\'s own name', async () => {
    const all = ['D:\\work\\app', 'E:\\other\\app'];
    expect(projects.displayName('D:\\work\\app', all)).toBe('app · work');
    expect(projects.displayName(WORKSPACE, all)).toBe('Chats without a project');
    projects.rename('D:\\work\\app', 'Main app');
    expect(projects.displayName('D:\\work\\app', all)).toBe('Main app');
  });

  it('keeps folders of chats per project; deleting one keeps its chats', () => {
    const group = projects.addGroup('D:\\work\\app', 'chat-1');
    expect(projects.groupsOf('d:\\work\\app\\')).toEqual([group]);
    expect(projects.groupOf('D:\\work\\app', 'chat-1')).toEqual(group);
    projects.deleteGroup('D:\\work\\app', group);
    expect(projects.groupsOf('D:\\work\\app')).toEqual([]);
    expect(projects.groupOf('D:\\work\\app', 'chat-1')).toBeNull();
  });

  it('a folder picked for a new chat is shown again and goes first', () => {
    projects.hide('E:\\other\\app');
    expect(projects.folders()).not.toContain('E:\\other\\app');
    projects.setFolder('E:\\other\\app');
    expect(projects.hidden()).toEqual([]);
    expect(projects.folders()[0]).toBe('E:\\other\\app');
  });
});
