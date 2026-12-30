import { ComponentFixture, TestBed } from '@angular/core/testing';
import { AgentSettings } from '../../../agent-settings/agent-settings';
import { Menus } from '../../../shared/menu/menus';
import { ChatSession } from '../../session/chat-session';
import { ChatHeader } from './chat-header';

describe('ChatHeader', () => {
  let component: ChatHeader;
  let fixture: ComponentFixture<ChatHeader>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [ChatHeader],
    }).compileComponents();

    fixture = TestBed.createComponent(ChatHeader);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('session', new ChatSession('new:1', null, 'C:\\work', 'A chat'));
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });

  /** The chat's menu with this model server: the row that opens the server's page, if it is there. */
  function consoleRow(online: boolean, local: boolean) {
    const server = { online, local, models: [], ctx: 0, kind: 'strata' };
    TestBed.inject(AgentSettings).answer.set({ values: {}, effective: { base_url: 'http://192.168.0.10:1234/v1' }, server });
    fixture.componentRef.setInput('session', new ChatSession('app-1', 'app-1', 'C:\\work', 'A chat'));
    fixture.detectChanges();
    fixture.nativeElement.querySelector('.more').click();
    const entries = TestBed.inject(Menus).current()?.entries ?? [];
    expect(entries.length).toBeGreaterThan(3);
    return entries.find((entry) => typeof entry === 'object' && 'icon' in entry && entry.icon === 'external');
  }

  it("opens the page of whatever model server runs, at that server's address", () => {
    const opened = vi.spyOn(window, 'open').mockReturnValue(null);
    const row = consoleRow(true, true) as { sub: string; run: () => void };
    expect(row.sub).toBe('http://192.168.0.10:1234/');
    row.run();
    expect(opened).toHaveBeenCalledWith('http://192.168.0.10:1234/', '_blank', 'noopener,noreferrer');
  });

  it('has no such row while the server is off, or for a cloud', () => {
    expect(consoleRow(false, true)).toBeUndefined();
    expect(consoleRow(true, false)).toBeUndefined();
  });

  it('a new chat has the menu only for that row', () => {
    const more = () => fixture.nativeElement.querySelector('.more');
    expect(more()).toBeNull();
    const server = { online: true, local: true, models: [], ctx: 0, kind: 'strata' };
    TestBed.inject(AgentSettings).answer.set({ values: {}, effective: { base_url: 'http://127.0.0.1:8080/v1' }, server });
    fixture.detectChanges();
    more().click();
    expect(TestBed.inject(Menus).current()?.entries.length).toBe(1);
  });
});
