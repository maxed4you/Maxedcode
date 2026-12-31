import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ProgramState } from './program-state';

describe('ProgramState', () => {
  let component: ProgramState;
  let fixture: ComponentFixture<ProgramState>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [ProgramState],
    }).compileComponents();

    fixture = TestBed.createComponent(ProgramState);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('server', { kind: 'ollama', label: 'Ollama', installed: true, running: true, base: 'http://127.0.0.1:11434/v1', loaded: {}, ways: [{ id: 'builtin', type: 'builtin', source: 'builtin' }], models: [{ id: 'qwen3', name: 'qwen3', pick_ctx: 32768 }], options: [], opts: {}, last_way: '', last_model: null });
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });

  it('says what runs, and offers to remember only a start by hand', async () => {
    const page: HTMLElement = fixture.nativeElement;
    expect(page.textContent).not.toContain('engRemember');
    const basalt = { kind: 'auto:basalt', label: 'Basalt', installed: true, running: true, base: 'http://127.0.0.1:8080/v1', loaded: { model: 'Qwen4', ctx: 131072 }, ways: [], models: [], options: [], opts: {}, last_way: '', last_model: null, engine: { name: 'Basalt', command: '', recipe: 'basalt' } };
    fixture.componentRef.setInput('server', basalt);
    await fixture.whenStable();
    expect(page.querySelector('.name')?.textContent).toBe('Qwen4 · 128K');
    expect(page.textContent).toContain('engRemember');
    fixture.componentRef.setInput('server', { ...basalt, by_app: true });
    await fixture.whenStable();
    expect(page.textContent).not.toContain('engRemember');
  });
});
