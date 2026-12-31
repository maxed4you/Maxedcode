import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ModalService } from './shared/modal/modal';
import { App } from './app';

describe('App', () => {
  let component: App;
  let fixture: ComponentFixture<App>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [App],
    }).compileComponents();

    fixture = TestBed.createComponent(App);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });

  it('closing asks about running chats, then about a model started from here', async () => {
    let answers: string[] = [];
    let titles: (string | undefined)[] = [];
    TestBed.inject(ModalService).openModal = <R>(data: { title?: string }) => {
      titles.push(data.title);
      return Promise.resolve(answers.shift() as R | undefined);
    };
    const close = (running: number, model: string, ...given: string[]) => {
      answers = given;
      titles = [];
      return (component as unknown as { askToClose(running: number, model: string): Promise<string> }).askToClose(running, model);
    };
    expect(await close(0, 'Basalt', 'off')).toBe('model-off');
    expect(titles).toEqual(['window.modelLeft']);
    expect(await close(0, 'Basalt', 'stays')).toBe('close');
    expect(await close(0, 'Basalt')).toBe('cancel');
    expect(await close(1, 'Basalt', 'stop', 'off')).toBe('stop+model-off');
    expect(await close(1, 'Basalt', 'background')).toBe('background'); // it needs the model: not asked
    expect(await close(2, '', 'stop')).toBe('stop');
  });
});
