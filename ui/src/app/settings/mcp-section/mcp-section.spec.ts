import { ComponentFixture, TestBed } from '@angular/core/testing';
import { FolderCli } from '../../cli/folder-cli';
import { FakeServerApi } from '../../server/fake-server-api';
import { fakeServer } from '../../server/fake-server';
import { ServerApi } from '../../server/server-api';
import { McpSection } from './mcp-section';

const LISTS = {
  mcp: [
    { name: 'sentry', url: 'https://mcp.sentry.dev/mcp', oauth: true, signedIn: false, command: '' },
    { name: 'grafana', url: 'https://mcp.grafana.com/mcp', oauth: true, signedIn: true, command: '' },
    { name: 'chrome-devtools', url: '', oauth: false, signedIn: false, command: 'npx -y chrome-devtools-mcp@latest' },
  ],
  files: { mcp: 'C:/maxed/configs/mcp.json' },
};

describe('McpSection', () => {
  let component: McpSection;
  let fixture: ComponentFixture<McpSection>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [McpSection],
      providers: [fakeServer({ '/api/cli': LISTS, 'POST /api/cli': LISTS })],
    }).compileComponents();

    fixture = TestBed.createComponent(McpSection);
    component = fixture.componentInstance;
    await TestBed.inject(FolderCli).load('C:/work', true);
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });

  it('offers a sign-in to an OAuth server that has none, a sign-out to one that has, nothing to the rest', () => {
    const rows = [...fixture.nativeElement.querySelectorAll('mx-settings-item')] as HTMLElement[];
    expect(rows.map((row) => row.querySelector('.btn')?.textContent?.trim() ?? '')).toEqual(['mcp.signIn', 'mcp.signOut', '']);
    expect(rows[1].querySelector('.tag')).not.toBeNull();
  });

  it('a sign-in asks the server to open the browser for that one', async () => {
    const server = TestBed.inject(ServerApi) as unknown as FakeServerApi;
    (fixture.nativeElement.querySelector('mx-settings-item .btn') as HTMLButtonElement).click();
    await fixture.whenStable();
    expect(server.posted.at(-1)?.body).toEqual({ cwd: 'C:/work', do: 'mcp-login', name: 'sentry' });
    expect(server.got.filter((path) => path.startsWith('/api/cli')).length).toBe(2); // read again after it
  });

  it('reads the list again when the window comes back to the front (a sign-in done in the browser)', async () => {
    const server = TestBed.inject(ServerApi) as unknown as FakeServerApi;
    window.dispatchEvent(new Event('focus'));
    await fixture.whenStable();
    expect(server.got.filter((path) => path.startsWith('/api/cli')).length).toBe(2);
  });
});
