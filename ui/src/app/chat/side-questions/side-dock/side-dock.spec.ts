import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ServerApi } from '../../../server/server-api';
import { ChatSession } from '../../session/chat-session';
import { SideQuestions } from '../side-questions';
import { SideDock } from './side-dock';

describe('SideDock', () => {
  let fixture: ComponentFixture<SideDock>;
  let sideQuestions: SideQuestions;
  let session: ChatSession;
  /** What the page asked, and how its answer's lines come and end. */
  let body: { id: string; stream: boolean };
  let say: (line: object) => void;
  let end: (error?: Error) => void;

  const page = () => fixture.nativeElement as HTMLElement;
  const cards = () => page().querySelectorAll('.card').length;
  const sides = () => session.entries().filter((entry) => entry.kind === 'side').length;
  /** The answer's text is drawn once per frame. */
  const drawn = async () => {
    await new Promise((done) => requestAnimationFrame(done));
    await fixture.whenStable();
  };

  beforeEach(async () => {
    const readLines = (_path: string, asked: typeof body, onLine: (line: unknown) => void) => {
      body = asked;
      return new Promise<void>((resolve, reject) => {
        say = (line) => onLine({ id: asked.id, ...line });
        end = (error) => (error ? reject(error) : resolve());
      });
    };
    await TestBed.configureTestingModule({
      imports: [SideDock],
      providers: [{ provide: ServerApi, useValue: { readLines, get: () => new Promise(() => undefined) } }],
    }).compileComponents();
    sideQuestions = TestBed.inject(SideQuestions);
    session = new ChatSession('k', 'app-1', '', '');
    fixture = TestBed.createComponent(SideDock);
    fixture.componentRef.setInput('session', session);
    await fixture.whenStable();
  });

  it('shows the reasoning while the model thinks, folded once the answer comes', async () => {
    void sideQuestions.ask(session, 'why?');
    say({ type: 'btw_delta', reasoning: 'they ask why' });
    await drawn();
    expect(body.stream).toBe(true);
    expect(page().querySelector('.think')?.textContent).toBe('they ask why');
    say({ type: 'btw_delta', text: 'Because' });
    say({ type: 'btw', question: 'why?', text: 'Because.' });
    end();
    await drawn();
    expect(page().querySelector('.think')).toBeNull();
    expect(page().querySelector('.think-item')).not.toBeNull();
    expect(page().querySelector('.text')?.textContent?.trim()).toBe('Because.');
    expect(page().querySelector('.spin')).toBeNull();
  });

  it('during a turn it waits for the step, then the answer comes in the lines of the turn', async () => {
    session.running.set(true);
    void sideQuestions.ask(session, 'why?');
    say({ queued: true });
    end();
    await drawn();
    const answer = sideQuestions.of(session)[0].answer;
    expect(answer.waiting()).toBe(true);
    sideQuestions.line(session, { type: 'btw_start', id: body.id, question: 'why?' });
    expect(answer.waiting()).toBe(false);
    sideQuestions.line(session, { type: 'btw', id: body.id, question: 'why?', text: 'Because.' });
    expect([answer.phase(), answer.textSoFar, cards(), sides()]).toEqual(['done', 'Because.', 1, 0]);
  });

  it('the turn may answer before the server said it has the question', () => {
    session.running.set(true);
    void sideQuestions.ask(session, 'why?');
    sideQuestions.line(session, { type: 'btw', id: body.id, question: 'why?', text: 'Because.' });
    say({ queued: true });
    const card = sideQuestions.of(session)[0];
    expect([card.answer.phase(), card.answer.waiting(), sides()]).toEqual(['done', false, 0]);
  });

  it('closed before the answer it goes on in the chat, closed after it is gone', async () => {
    void sideQuestions.ask(session, 'why?');
    expect(sideQuestions.dismiss(session)).toBe(true);
    expect(sides()).toBe(1);
    say({ type: 'btw', question: 'why?', text: 'Because.' });
    expect(sides()).toBe(1);
    void sideQuestions.ask(session, 'and?');
    say({ type: 'btw', question: 'and?', text: 'So.' });
    expect(sideQuestions.dismiss(session)).toBe(true);
    expect(sideQuestions.dismiss(session)).toBe(false);
    await fixture.whenStable();
    expect([cards(), sides()]).toEqual([0, 1]);
  });

  it('a new question folds the one before it; another chat has its own', async () => {
    void sideQuestions.ask(session, 'one?');
    void sideQuestions.ask(session, 'two?');
    expect(sideQuestions.of(session).map((card) => card.folded())).toEqual([true, false]);
    fixture.componentRef.setInput('session', new ChatSession('other', 'app-2', '', ''));
    await fixture.whenStable();
    expect(cards()).toBe(0);
    fixture.componentRef.setInput('session', new ChatSession('again', 'app-1', '', ''));
    await fixture.whenStable();
    expect(cards()).toBe(2);
  });

  it('a lost answer says so instead of waiting for ever', async () => {
    void sideQuestions.ask(session, 'why?');
    const first = sideQuestions.of(session)[0].answer;
    end(new Error('offline'));
    await drawn();
    expect([first.phase(), first.errors()]).toEqual(['done', ['offline']]);
    session.running.set(true);
    void sideQuestions.ask(session, 'why?');
    say({ queued: true });
    sideQuestions.turnOver(session);
    expect(sideQuestions.of(session)[1].answer.phase()).toBe('done');
  });

  it('a question of the page before a reload goes into the chat; a delta of an unknown one goes nowhere', () => {
    sideQuestions.line(session, { type: 'btw_delta', id: 'btw-x', text: 'aloud' });
    expect(sides()).toBe(0);
    sideQuestions.line(session, { type: 'btw_start', id: 'btw-y', question: 'why?' });
    sideQuestions.line(session, { type: 'btw', id: 'btw-y', question: 'why?', text: 'stopped', stopped: true });
    const entry = session.entries()[0];
    expect(entry.kind === 'side' && [entry.answer.phase(), entry.answer.textSoFar]).toEqual(['stopped', '']);
  });
});
