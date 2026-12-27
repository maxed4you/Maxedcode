import { ComponentFixture, TestBed } from '@angular/core/testing';
import { AgentSettings } from '../../agent-settings/agent-settings';
import { Language } from '../../language/language';
import { fakeServer } from '../../server/fake-server';
import { ConnectionNow } from './connection-now';

describe('ConnectionNow', () => {
  let fixture: ComponentFixture<ConnectionNow>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [ConnectionNow],
      providers: [
        fakeServer({
          '/api/texts': { lang: 'en', texts: { addrFrom: 'from', startedHere: 'started here', nowOff: 'off now' }, languages: [] },
          '/api/settings': {
            values: {},
            effective: { model: 'qwen3-30b', base_url: 'http://127.0.0.1:1234/v1' },
            server: { online: true, kind: 'lmstudio', ctx: 32768, started_here: true, models: [] },
          },
          '/api/efforts': { efforts: [] },
        }),
      ],
    }).compileComponents();
    await TestBed.inject(Language).use('en');
    await TestBed.inject(AgentSettings).load();
    fixture = TestBed.createComponent(ConnectionNow);
    await fixture.whenStable();
  });

  it('says what the agent works with, at which address, and that this window started it', () => {
    const page: HTMLElement = fixture.nativeElement;
    expect(page.querySelector('.main')?.textContent).toContain('LM Studio');
    const where = page.querySelector('.sub')?.textContent ?? '';
    expect(where).toContain('from 127.0.0.1:1234');
    expect(where).toContain('started here');
    expect(where.split('from').length).toBe(2); // the address is said once
  });
});
