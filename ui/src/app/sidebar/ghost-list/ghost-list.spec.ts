import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ChatSessions } from '../../chat/session/chat-sessions';
import { Chats } from '../../chats/chats';
import { GhostList } from './ghost-list';

describe('GhostList', () => {
  let fixture: ComponentFixture<GhostList>;
  const chat = { id: 'app-1', title: 'Kept', ts: 1, cwd: 'C:\\w', project: 'w', running: false };
  const ghost = { ...chat, id: 'ghost-1', title: 'Not kept', ghost: true };

  beforeEach(async () => {
    await TestBed.configureTestingModule({ imports: [GhostList] }).compileComponents();
    TestBed.inject(Chats).list.set([chat, ghost]);
    fixture = TestBed.createComponent(GhostList);
    await fixture.whenStable();
  });

  it('lists the temporary chats only', () => {
    expect([...fixture.nativeElement.querySelectorAll('.name')].map((name: HTMLElement) => name.textContent)).toEqual(['Not kept']);
  });

  it('its cross closes the chat and does not open it', () => {
    const sessions = TestBed.inject(ChatSessions);
    const open = vi.spyOn(sessions, 'open').mockResolvedValue();
    const remove = vi.spyOn(sessions, 'remove').mockResolvedValue();
    fixture.nativeElement.querySelector('.icon-btn').click();
    expect(remove).toHaveBeenCalledWith(ghost);
    expect(open).not.toHaveBeenCalled();
  });
});
