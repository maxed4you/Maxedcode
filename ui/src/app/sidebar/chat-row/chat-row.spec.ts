import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ChatRow } from './chat-row';

describe('ChatRow', () => {
  let component: ChatRow;
  let fixture: ComponentFixture<ChatRow>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [ChatRow],
    }).compileComponents();

    fixture = TestBed.createComponent(ChatRow);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('chat', { id: 'app-1', title: 'A chat', ts: 0, cwd: 'C:\\work', project: '', running: false });
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
