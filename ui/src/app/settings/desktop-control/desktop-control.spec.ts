import { ComponentFixture, TestBed } from '@angular/core/testing';
import { settled } from '../../../testing/settled';
import { AgentSettings } from '../../agent-settings/agent-settings';
import { AgentSettingsAnswer } from '../../agent-settings/interfaces/agent-settings-answer';
import { DesktopControl } from './desktop-control';

describe('DesktopControl', () => {
  let fixture: ComponentFixture<DesktopControl>;
  const sent: Record<string, unknown>[] = [];

  beforeEach(async () => {
    sent.length = 0;
    await TestBed.configureTestingModule({ imports: [DesktopControl] }).compileComponents();
    const settings = TestBed.inject(AgentSettings);
    const answer = { values: { computer_tool: false, computer_private: 'keepass, bitwarden' }, effective: {}, server: {}, desktop: true } as unknown as AgentSettingsAnswer;
    settings.answer.set(answer);
    vi.spyOn(settings, 'save').mockImplementation((changes) => {
      sent.push(changes);
      return Promise.resolve(answer);
    });
    fixture = TestBed.createComponent(DesktopControl);
    await fixture.whenStable();
  });

  it('is turned on without the voice, and keeps the list of programs when the field is left', async () => {
    const page = fixture.nativeElement as HTMLElement;
    const field = page.querySelector('input.field') as HTMLInputElement;
    expect(field.value).toBe('keepass, bitwarden');
    (page.querySelector('mx-toggle-switch button, mx-toggle-switch input') as HTMLElement).click();
    field.value = 'keepass, bank';
    field.dispatchEvent(new Event('input'));
    field.dispatchEvent(new Event('change'));
    await settled();
    expect(sent).toEqual([{ computer_tool: true }, { computer_private: 'keepass, bank' }]);
  });
});
