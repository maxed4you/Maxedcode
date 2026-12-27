import { ComponentFixture, TestBed } from '@angular/core/testing';
import { LaunchOptions } from './launch-options';

describe('LaunchOptions', () => {
  let component: LaunchOptions;
  let fixture: ComponentFixture<LaunchOptions>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [LaunchOptions],
    }).compileComponents();

    fixture = TestBed.createComponent(LaunchOptions);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('server', { kind: 'ollama', label: 'Ollama', installed: true, running: true, base: 'http://127.0.0.1:11434/v1', loaded: {}, ways: [{ id: 'builtin', type: 'builtin', source: 'builtin' }], models: [{ id: 'qwen3', name: 'qwen3', pick_ctx: 32768 }], options: [], opts: {}, last_way: '', last_model: null });
    fixture.componentRef.setInput('chosen', { way: 'builtin', wayObject: { id: 'builtin', type: 'builtin', source: 'builtin' }, model: { id: 'qwen3', name: 'qwen3' }, ctx: 32768, opts: {} });
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
