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
});
