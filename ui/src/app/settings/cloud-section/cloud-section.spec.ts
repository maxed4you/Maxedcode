import { ComponentFixture, TestBed } from '@angular/core/testing';
import { settled } from '../../../testing/settled';
import { Language } from '../../language/language';
import { fakeServer } from '../../server/fake-server';
import { FakeServerApi } from '../../server/fake-server-api';
import { ServerApi } from '../../server/server-api';
import { CloudSection } from './cloud-section';

const account = { id: 'a1', label: 'gemini', base_url: 'https://g.example/v1/', has_key: true, model: 'flash', models: ['flash', 'pro'] };
const answer = { enabled: true, accounts: [account], providers: {}, allow_subagents: true, auto_approve: false, max_tokens: 8192, notes: {} };

describe('CloudSection', () => {
  async function show(data: object): Promise<ComponentFixture<CloudSection>> {
    await TestBed.configureTestingModule({
      imports: [CloudSection],
      providers: [
        fakeServer({
          '/api/texts': { lang: 'en', texts: { cloudAnswering: '{n} of {all} answer', cloudKeyFails: 'no model answers' }, languages: [] },
          '/api/cloud': data,
          'POST /api/cloud': data,
        }),
      ],
    }).compileComponents();
    await TestBed.inject(Language).use('en');
    const fixture = TestBed.createComponent(CloudSection);
    await fixture.whenStable();
    await settled();
    await fixture.whenStable();
    return fixture;
  }

  it('turns the helper off', async () => {
    const page: HTMLElement = (await show(answer)).nativeElement;
    page.querySelector<HTMLElement>('mx-toggle-switch button, mx-toggle-switch input')!.click();
    const server = TestBed.inject(ServerApi) as unknown as FakeServerApi;
    expect(server.posted.at(-1)).toEqual({ path: '/api/cloud', body: { do: 'options', enabled: false } });
  });

  it('says how many models answer, and why a key gives nothing', async () => {
    const some = await show({ ...answer, accounts: [{ ...account, health: { flash: '', pro: '429 limit: 0' } }] });
    expect(some.nativeElement.textContent).toContain('1 of 2 answer');
    TestBed.resetTestingModule();
    const none = await show({ ...answer, accounts: [{ ...account, health: { flash: '401 Invalid key' } }] });
    expect(none.nativeElement.textContent).toContain('no model answers');
    expect(none.nativeElement.querySelector('.why')?.textContent).toContain('401 Invalid key');
  });
});
