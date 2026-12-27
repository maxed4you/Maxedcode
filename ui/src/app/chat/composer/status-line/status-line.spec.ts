import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ChatSession } from '../../session/chat-session';
import { StatusLine } from './status-line';

describe('StatusLine', () => {
  let component: StatusLine;
  let fixture: ComponentFixture<StatusLine>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [StatusLine],
    }).compileComponents();

    fixture = TestBed.createComponent(StatusLine);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('session', new ChatSession('new:1', null, 'C:\\work', 'A chat'));
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
