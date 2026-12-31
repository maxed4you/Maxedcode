import { ComponentFixture, TestBed } from '@angular/core/testing';
import { settled } from '../../../testing/settled';
import { Language } from '../../language/language';
import { fakeServer } from '../../server/fake-server';
import { OtherAgents } from './other-agents';

describe('OtherAgents', () => {
  let fixture: ComponentFixture<OtherAgents>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [OtherAgents],
      providers: [
        fakeServer({
          '/api/texts': { lang: 'en', texts: { othersBusy: 'busy', othersFree: 'free', othersClosed: 'no messages' }, languages: [] },
          '/api/peers': {
            agents: [
              { ref: 'claude:1a2b3c', program: 'Claude Code', name: 'Fix the parser', cwd: 'C:\\work', state: 'busy', closed: false },
              { ref: 'agy:4d5e6f', program: 'Antigravity', name: '', cwd: '', state: 'free', closed: true },
            ],
          },
        }),
      ],
    }).compileComponents();
    await TestBed.inject(Language).use('en');
    fixture = TestBed.createComponent(OtherAgents);
    await fixture.whenStable();
    await settled();
    await fixture.whenStable();
  });

  it('lists the open agents with what they do now', () => {
    const rows = [...(fixture.nativeElement as HTMLElement).querySelectorAll('mx-settings-item')].map((row) => row.textContent);
    expect(rows[0]).toContain('Fix the parser');
    expect(rows[0]).toContain('Claude Code · busy');
    expect(rows[1]).toContain('Antigravity · free · no messages');
  });
});
