import { ComponentFixture, TestBed } from '@angular/core/testing';
import { AgentSettings } from '../../agent-settings/agent-settings';
import { FakeServerApi } from '../../server/fake-server-api';
import { fakeServer } from '../../server/fake-server';
import { ServerApi } from '../../server/server-api';
import { AnswersSection } from './answers-section';

const SETTINGS = {
  values: { temperature: 0.6 },
  effective: { model: 'qwen4', effort: 'medium', temperature: 0.6, top_p: 0.95 },
  server: { online: true, models: [], ctx: 131072, kind: 'strata' },
};

describe('AnswersSection', () => {
  let fixture: ComponentFixture<AnswersSection>;
  const field = (name: string) => fixture.nativeElement.querySelector(`input[aria-label="${name}"]`) as HTMLInputElement;
  const posted = () => (TestBed.inject(ServerApi) as unknown as FakeServerApi).posted.filter(({ path }) => path === '/api/settings');

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [AnswersSection],
      providers: [fakeServer({ '/api/settings': SETTINGS, 'POST /api/settings': SETTINGS, '/api/efforts': { efforts: ['low', 'medium', 'high'] } })],
    }).compileComponents();
    await TestBed.inject(AgentSettings).load();
    fixture = TestBed.createComponent(AnswersSection);
    await fixture.whenStable();
  });

  it('shows what is set, and what is in use where nothing is', () => {
    expect(field('temperature').value).toBe('0.6');
    expect([field('top_p').value, field('top_p').placeholder]).toEqual(['', '0.95']);
  });

  it('keeps a value as soon as its field is left; an empty one goes back to the default', async () => {
    field('top_p').value = '0,9';
    field('top_p').dispatchEvent(new Event('change'));
    field('temperature').value = '';
    field('temperature').dispatchEvent(new Event('change'));
    await fixture.whenStable();
    expect(posted().map(({ body }) => body)).toEqual([{ top_p: '0.9' }, { temperature: null }]);
  });

  it('keeps the level the slider stopped at, also when the section is left at once', async () => {
    const slider = fixture.nativeElement.querySelector('input[type=range]') as HTMLInputElement;
    slider.value = '2';
    slider.dispatchEvent(new Event('input'));
    fixture.destroy();
    expect(posted().map(({ body }) => body)).toEqual([{ effort: 'high' }]);
  });
});
