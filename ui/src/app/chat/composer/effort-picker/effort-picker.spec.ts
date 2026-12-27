import { ComponentFixture, TestBed } from '@angular/core/testing';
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
});
