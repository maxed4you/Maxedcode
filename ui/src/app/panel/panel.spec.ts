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
