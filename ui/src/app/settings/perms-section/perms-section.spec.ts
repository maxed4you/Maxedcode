import { ComponentFixture, TestBed } from '@angular/core/testing';
import { FolderCli } from '../../cli/folder-cli';
import { FakeServerApi } from '../../server/fake-server-api';
import { ServerApi } from '../../server/server-api';
import { fakeServer } from '../../server/fake-server';
import { Toasts } from '../../shared/toast/toasts';
import { PermsSection } from './perms-section';

const LISTS = {
  cwd: 'C:\\work', skills: [], commands: [], agents: [], tools: [], mcp: [], hooks: [], memory: [], files: {}, agent_timeout: null, agent_out: null,
  rules: { allow: [{ rule: 'powershell(git status)', own: true }], deny: [], ask: [{ rule: 'py_run', own: false }] },
};

describe('PermsSection', () => {
  let fixture: ComponentFixture<PermsSection>;
  const posted = () => (TestBed.inject(ServerApi) as unknown as FakeServerApi).posted.map(({ body }) => body as Record<string, string>);

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [PermsSection],
      providers: [fakeServer({ '/api/cli': LISTS, 'POST /api/cli': LISTS })],
    }).compileComponents();
    await TestBed.inject(FolderCli).load('C:\\work');
    fixture = TestBed.createComponent(PermsSection);
    await fixture.whenStable();
  });

  it('removes a rule of its own at once, and the toast puts it back', async () => {
    const buttons = fixture.nativeElement.querySelectorAll('mx-settings-item .icon-btn');
    expect(buttons.length).toBe(1); // the rule of settings.json has none
    buttons[0].click();
    await fixture.whenStable();
    expect(posted().at(-1)).toMatchObject({ do: 'rule-remove', kind: 'allow', rule: 'powershell(git status)' });
    TestBed.inject(Toasts).act();
    await fixture.whenStable();
    expect(posted().at(-1)).toMatchObject({ do: 'rule-add', kind: 'allow', rule: 'powershell(git status)' });
  });
});
