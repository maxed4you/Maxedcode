import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ChatSession } from '../../session/chat-session';
import { ModelServerState } from '../../../agent-settings/model-server-state';
import { ModelMenu } from './model-menu';

describe('ModelMenu', () => {
  let component: ModelMenu;
  let fixture: ComponentFixture<ModelMenu>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [ModelMenu],
    }).compileComponents();

    fixture = TestBed.createComponent(ModelMenu);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('session', new ChatSession('new:1', null, 'C:\\work', 'A chat'));
    fixture.componentRef.setInput('anchor', document.createElement('button'));
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });

  it('Start models opens the small start window in its place, and back again', async () => {
    const page: HTMLElement = fixture.nativeElement;
    [...page.querySelectorAll<HTMLButtonElement>('.mi')].at(-1)!.click();
    await fixture.whenStable();
    expect(page.querySelector('mx-quick-start')).not.toBeNull();
    expect(page.querySelector('mx-effort-picker')).toBeNull();
    page.querySelector<HTMLButtonElement>('mx-quick-start .icon-btn')!.click();
    await fixture.whenStable();
    expect(page.querySelector('mx-effort-picker')).not.toBeNull();
  });

  it('a model started from here can be turned off, one started by hand is not offered', async () => {
    const page: HTMLElement = fixture.nativeElement;
    expect(page.querySelector('.off')).toBeNull();
    TestBed.inject(ModelServerState).ours.set({ kind: 'auto:basalt', base: 'http://127.0.0.1:8080/v1', label: 'Basalt', model: 'Qwen4' });
    await fixture.whenStable();
    expect(page.querySelector('.off .sub')?.textContent).toContain('Qwen4');
  });

  it('a click in the question before a start does not close it, one outside does', () => {
    let closed = 0;
    component.closed.subscribe(() => closed++);
    const overlay = document.createElement('div');
    overlay.className = 'cdk-overlay-container';
    document.body.append(overlay);
    overlay.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }));
    expect(closed).toBe(0);
    overlay.remove();
    document.body.dispatchEvent(new MouseEvent('mousedown', { bubbles: true }));
    expect(closed).toBe(1);
  });
});
