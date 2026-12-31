import { ComponentFixture, TestBed } from '@angular/core/testing';
import { FolderCli } from '../../cli/folder-cli';
import { FakeServerApi } from '../../server/fake-server-api';
import { fakeServer } from '../../server/fake-server';
import { ServerApi } from '../../server/server-api';
import { makeRule } from './make-rule';
import { RuleForm } from './rule-form';

const LISTS = {
  cwd: 'C:\\work', skills: [], commands: [], agents: [], tools: [{ name: 'powershell' }, { name: 'py_run' }], mcp: [], hooks: [], memory: [],
  files: {}, agent_timeout: null, agent_out: null, rules: { allow: [], deny: [], ask: [] },
};

describe('RuleForm', () => {
  let fixture: ComponentFixture<RuleForm>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [RuleForm],
      providers: [fakeServer({ '/api/cli': LISTS, 'POST /api/cli': LISTS })],
    }).compileComponents();
    await TestBed.inject(FolderCli).load('C:\\work');
    fixture = TestBed.createComponent(RuleForm);
    await fixture.whenStable();
  });

  it('has nothing to add until a command is picked: "any command" is a choice of its own', async () => {
    const add = () => fixture.nativeElement.querySelector('.set-add > .btn') as HTMLButtonElement;
    expect(add().disabled).toBe(true);
    (fixture.nativeElement.querySelector('.chip') as HTMLButtonElement).click();
    await fixture.whenStable();
    expect(add().disabled).toBe(false);
  });

  it('makes a rule with clicks alone: a command picked, then Add', async () => {
    const chips = [...fixture.nativeElement.querySelectorAll('.chip')] as HTMLButtonElement[];
    chips.find((chip) => chip.textContent === 'git status')!.click();
    await fixture.whenStable();
    (fixture.nativeElement.querySelector('.set-add > .btn') as HTMLButtonElement).click();
    await fixture.whenStable();
    const { posted } = TestBed.inject(ServerApi) as unknown as FakeServerApi;
    expect(posted.at(-1)?.body).toMatchObject({ do: 'rule-add', kind: 'allow', rule: makeRule('allow', 'run', 'git status') });
  });
});
