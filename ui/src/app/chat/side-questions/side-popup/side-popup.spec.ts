import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ServerApi } from '../../../server/server-api';
import { ChatSession } from '../../session/chat-session';
import { SideQuestions } from '../side-questions';
import { SidePopup } from './side-popup';

describe('SidePopup', () => {
  let fixture: ComponentFixture<SidePopup>;
  let sideQuestions: SideQuestions;
  let session: ChatSession;
  let input: HTMLTextAreaElement;
  let reply: (answer: object) => void;
  let sent: number;

  const press = (key: string) => input.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true, cancelable: true }));

  beforeEach(async () => {
    const post = () => new Promise<object>((resolve) => (reply = resolve));
    await TestBed.configureTestingModule({
      imports: [SidePopup],
      providers: [{ provide: ServerApi, useValue: { post, get: () => new Promise(() => undefined) } }],
    }).compileComponents();
    sideQuestions = TestBed.inject(SideQuestions);
    session = new ChatSession('k', 'app-1', '', '');
    fixture = TestBed.createComponent(SidePopup);
    await fixture.whenStable();
    // the chat's input: Enter sends what is in it
    sent = 0;
    input = document.body.appendChild(document.createElement('textarea'));
    input.addEventListener('keydown', (event) => {
      if (event.key !== 'Enter') return;
      event.preventDefault();
      sent++;
      void sideQuestions.ask(session, 'why?');
    });
  });

  afterEach(() => input.remove());

  it('stays open after the Enter that sent the question', async () => {
    press('Enter');
    expect(sideQuestions.popup()?.question).toBe('why?');
    reply({ text: 'because' });
    await fixture.whenStable();
    expect(sideQuestions.popup()?.answer.phase()).not.toBe('running');
  });

  it('closes on the next Enter, which does not reach the input', () => {
    press('Enter');
    press('Enter');
    expect(sideQuestions.popup()).toBeNull();
    expect(sent).toBe(1);
  });

  it('closed before the answer came: the question goes on in the chat', async () => {
    press('Enter');
    press('Escape');
    expect(sideQuestions.popup()).toBeNull();
    expect(session.entries().filter((entry) => entry.kind === 'side').length).toBe(1);
  });

  it('closed after the answer came: nothing goes into the chat', async () => {
    press('Enter');
    reply({ text: 'because' });
    await fixture.whenStable();
    press('Escape');
    expect(session.entries().length).toBe(0);
  });

  it('closed early while a turn answers: the answer comes into the chat once', async () => {
    press('Enter');
    press('Escape');
    reply({ queued: true, id: 'btw-1' });
    await fixture.whenStable();
    sideQuestions.answered(session, 'btw-1', 'why?', 'because', false);
    expect(session.entries().length).toBe(1);
  });
});
