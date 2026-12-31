import { TestBed } from '@angular/core/testing';
import { fakeServer } from '../server/fake-server';
import { START_PAGE } from './constants/start-page';
import { Panel } from './panel';

describe('Panel', () => {
  let panel: Panel;

  beforeEach(() => {
    localStorage.clear();
    TestBed.configureTestingModule({
      providers: [
        fakeServer({
          '/api/texts': { lang: 'en', texts: {}, languages: [] },
          '/api/pty-list': [{ id: 't7', cwd: 'C:\\work' }],
          '/api/mtime': { mtime: 1, dir: true },
        }),
      ],
    });
    panel = TestBed.inject(Panel);
  });

  it('opens a tab once and shows it', () => {
    panel.openFile('C:\\work\\a.py');
    panel.openFile('C:\\work\\a.py');
    expect(panel.tabs().length).toBe(1);
    expect(panel.active()).toBe(panel.tabs()[0].id);
    expect(panel.tabs()[0].label).toBe('a.py');
  });

  it('shows the start page when the shown tab closes', () => {
    panel.openFile('C:\\work\\a.py');
    panel.close(panel.tabs()[0].id);
    expect(panel.tabs()).toEqual([]);
    expect(panel.active()).toBe(START_PAGE);
  });

  it('keeps one tab for the files looked at from the explorer, until one is kept', () => {
    const labels = () => panel.tabs().map((tab) => tab.label);
    panel.openFiles('C:\\work');
    panel.openFile('C:\\work\\a.py', true);
    panel.openFile('C:\\work\\b.py', true);
    expect(labels()).toEqual(['work', 'b.py']);
    panel.keepTab(panel.active());
    panel.openFile('C:\\work\\c.py', true);
    expect(labels()).toEqual(['work', 'b.py', 'c.py']);
    panel.close(panel.active());
    expect(panel.tabs().find((tab) => tab.id === panel.active())?.label).toBe('b.py');
  });

  it('closes several tabs at once and shows the nearest one left', () => {
    for (const name of ['a', 'b', 'c', 'd']) panel.openFile(name);
    const [a, b, c, d] = panel.tabs().map((tab) => tab.id);
    panel.show(b);
    panel.close(b, c);
    expect(panel.active()).toBe(d);
    panel.close(d);
    expect(panel.active()).toBe(a);
    panel.openFile('e');
    panel.close(a);
    expect(panel.tabs().map((tab) => tab.label)).toEqual(['e']);
    expect(panel.active()).toBe(panel.tabs()[0].id);
  });

  it('steps through the tabs and the start page, around the ends', () => {
    panel.openFile('a');
    panel.openFile('b');
    const [a, b] = panel.tabs().map((tab) => tab.id);
    panel.step(1);
    expect(panel.active()).toBe(START_PAGE);
    panel.step(-1);
    expect(panel.active()).toBe(b);
    panel.step(-1);
    expect(panel.active()).toBe(a);
  });

  it('opens the chat folder in a tab of its own when its explorer went elsewhere', () => {
    panel.openFiles('C:\\work');
    panel.filesMoved(panel.active(), 'D:\\');
    panel.openFiles('C:\\work');
    panel.openFiles('D:\\');
    expect(panel.tabs().map((tab) => tab.label)).toEqual(['D:', 'work']);
  });

  it('opens a mentioned folder as files', async () => {
    await panel.openPath('C:\\work\\src');
    expect(panel.tabs()[0].kind).toBe('files');
  });

  it('brings back the kept tabs and the running terminals after a reload', async () => {
    panel.openFile('C:\\work\\a.py');
    panel.openTerminal('C:\\work');
    const fresh = TestBed.runInInjectionContext(() => new Panel());
    await fresh.restore();
    expect(fresh.tabs().map((tab) => tab.kind)).toEqual(['file', 'terminal']);
    expect(fresh.tabs()[1].terminalId).toBe('t7');
  });
});
