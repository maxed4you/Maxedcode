import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ChatSession } from '../../session/chat-session';
import { TraceView } from './trace-view';

describe('TraceView', () => {
  let component: TraceView;
  let fixture: ComponentFixture<TraceView>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [TraceView],
    }).compileComponents();

    fixture = TestBed.createComponent(TraceView);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('session', new ChatSession('new:1', null, 'C:\\work', 'A chat'));
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
