import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ChatSession } from '../../session/chat-session';
import { QueueList } from './queue-list';

describe('QueueList', () => {
  let component: QueueList;
  let fixture: ComponentFixture<QueueList>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [QueueList],
    }).compileComponents();

    fixture = TestBed.createComponent(QueueList);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('session', new ChatSession('new:1', null, 'C:\\work', 'A chat'));
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
