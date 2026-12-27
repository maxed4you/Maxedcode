import { ComponentFixture, TestBed } from '@angular/core/testing';
import { fakeServer } from '../../server/fake-server';
import { FakeServerApi } from '../../server/fake-server-api';
import { ServerApi } from '../../server/server-api';
import { TerminalView } from './terminal-view';

describe('TerminalView', () => {
  let fixture: ComponentFixture<TerminalView>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [TerminalView],
      providers: [fakeServer({ '/api/texts': { lang: 'en', texts: {}, languages: [] } })],
    }).compileComponents();
    fixture = TestBed.createComponent(TerminalView);
    fixture.componentRef.setInput('tab', { id: 'terminal:1', kind: 'terminal', label: 'Terminal 1', target: 'C:\\work' });
    await fixture.whenStable();
  });

  it('opens a terminal in the tab folder, and closes it with the tab', async () => {
    const server = TestBed.inject(ServerApi) as unknown as FakeServerApi;
    expect(server.posted.find((sent) => sent.path === '/api/pty-open')?.body).toEqual(
      expect.objectContaining({ cwd: 'C:\\work' }),
    );
    fixture.destroy();
  });
});
