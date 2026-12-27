import { ComponentFixture, TestBed } from '@angular/core/testing';
import { Language } from '../../language/language';
import { fakeServer } from '../../server/fake-server';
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
});
