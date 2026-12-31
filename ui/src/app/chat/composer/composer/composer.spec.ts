import { ComponentFixture, TestBed } from '@angular/core/testing';
import { OpenChats } from '../../session/open-chats';
import { Turns } from '../../session/turns';
import { SideQuestions } from '../../side-questions/side-questions';
import { Composer } from './composer';

describe('Composer', () => {
  let component: Composer;
  let fixture: ComponentFixture<Composer>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [Composer],
    }).compileComponents();

    fixture = TestBed.createComponent(Composer);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });

  it('Enter with nothing typed, and Esc, close a side answer instead of stopping the turn', () => {
    const session = TestBed.inject(OpenChats).current();
    const sideQuestions = TestBed.inject(SideQuestions);
    const stop = vi.spyOn(TestBed.inject(Turns), 'stop').mockImplementation(() => undefined);
    const input = (fixture.nativeElement as HTMLElement).querySelector('textarea')!;
    session.running.set(true);
    for (const key of ['Enter', 'Escape']) {
      void sideQuestions.ask(session, 'why?');
      input.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true }));
      expect(sideQuestions.of(session).length).toBe(0);
      expect(stop).not.toHaveBeenCalled();
    }
    input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true }));
    expect(stop).toHaveBeenCalledTimes(1);
    session.running.set(false);
  });
});
