import { ComponentFixture, TestBed } from '@angular/core/testing';
import { Language } from '../../language/language';
import { fakeServer } from '../../server/fake-server';
import { LaunchAnswer } from '../interfaces/launch-answer';
import { Launcher } from '../launcher';
import { LaunchPanel } from './launch-panel';

/** A program whose server runs, but which is not found on this PC (started from somewhere else). */
const RUNNING_ELSEWHERE = {
  kind: 'lmstudio',
  label: 'LM Studio',
  installed: false,
  running: true,
  base: 'http://127.0.0.1:1234/v1',
  loaded: {},
  ways: [],
  models: [],
  options: [],
  opts: {},
  last_way: '',
  last_model: null,
};

describe('LaunchPanel', () => {
  let fixture: ComponentFixture<LaunchPanel>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [LaunchPanel],
      providers: [
        fakeServer({
          '/api/texts': { lang: 'en', texts: { runDownload: 'Download', runNoProgram: '{x} runs, its program is not here' }, languages: [] },
          '/api/launch': { servers: [RUNNING_ELSEWHERE], job: null, recent: [], ours: null, last: '', searched: true },
        }),
      ],
    }).compileComponents();
    await TestBed.inject(Language).use('en');
    await TestBed.inject(Launcher).load();
    fixture = TestBed.createComponent(LaunchPanel);
    await fixture.whenStable();
  });

  it('offers no download of a program whose server runs', () => {
    const page: HTMLElement = fixture.nativeElement;
    expect(page.textContent).not.toContain('Download');
    expect(page.querySelector('.about')?.textContent).toContain('LM Studio');
  });

  it('shows the programs as tabs and the last starts as rows, and says what Start would start', async () => {
    const way = { id: 'builtin', type: 'builtin', source: 'builtin' };
    const basalt = { ...RUNNING_ELSEWHERE, kind: 'eng:basalt', label: 'Basalt', installed: true, running: false, ways: [way], models: [{ id: 'q', name: 'Qwen4-35B', pick_ctx: 131072 }] };
    const recent = [{ kind: 'eng:basalt', label: 'Basalt', way: 'builtin', model: 'Qwen4-35B', ctx: 131072 }];
    TestBed.inject(Launcher).data.set({ servers: [RUNNING_ELSEWHERE, basalt], job: null, recent, ours: null, last: '', searched: true } as unknown as LaunchAnswer);
    await fixture.whenStable();
    const page: HTMLElement = fixture.nativeElement;
    expect(page.querySelector('.again .about')?.textContent).toBe('Basalt · 128K');
    const tabs = [...page.querySelectorAll('[role=tab]')] as HTMLElement[];
    expect(tabs.map((tab) => tab.textContent?.trim())).toEqual(['LM Studio', 'Basalt']);
    tabs[1].click();
    await fixture.whenStable();
    expect(page.querySelector('.picked')?.textContent).toBe('Qwen4-35B · 128K');
  });
});
