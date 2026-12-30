import { ComponentFixture, TestBed } from '@angular/core/testing';
import { AgentSettings } from '../../../agent-settings/agent-settings';
import { ChatSession } from '../../session/chat-session';
import { EffortPicker } from './effort-picker';

describe('EffortPicker', () => {
  let component: EffortPicker;
  let fixture: ComponentFixture<EffortPicker>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [EffortPicker],
    }).compileComponents();

    fixture = TestBed.createComponent(EffortPicker);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('session', new ChatSession('new:1', null, 'C:\\work', 'A chat'));
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });

  it('says that a model without "off" always thinks', async () => {
    const note = () => fixture.nativeElement.querySelector('p');
    expect(note()).toBeNull();
    TestBed.inject(AgentSettings).efforts.set(['low', 'medium', 'high', 'xhigh', 'ultra']);
    await fixture.whenStable();
    expect(note()).toBeTruthy();
  });
});
