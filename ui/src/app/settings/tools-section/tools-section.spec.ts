import { ComponentFixture, TestBed } from '@angular/core/testing';
import { AgentSettings } from '../../agent-settings/agent-settings';
import { AgentSettingsAnswer } from '../../agent-settings/interfaces/agent-settings-answer';
import { ToolsSection } from './tools-section';

describe('ToolsSection', () => {
  let component: ToolsSection;
  let fixture: ComponentFixture<ToolsSection>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [ToolsSection],
    }).compileComponents();

    fixture = TestBed.createComponent(ToolsSection);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });

  it('has the control of the computer where there is one', () => {
    const section = component as unknown as { tabs(): { key: string }[] };
    const shown = () => section.tabs().some(({ key }) => key === 'desktop');
    expect(shown()).toBe(false);
    TestBed.inject(AgentSettings).answer.set({ values: {}, effective: {}, server: {}, desktop: true } as unknown as AgentSettingsAnswer);
    expect(shown()).toBe(true);
  });
});
