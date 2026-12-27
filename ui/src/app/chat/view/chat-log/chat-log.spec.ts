import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ChatSession } from '../../session/chat-session';
import { ChatLog } from './chat-log';

describe('ChatLog', () => {
  let component: ChatLog;
  let fixture: ComponentFixture<ChatLog>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [ChatLog],
    }).compileComponents();

    fixture = TestBed.createComponent(ChatLog);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('session', new ChatSession('new:1', null, 'C:\\work', 'A chat'));
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
