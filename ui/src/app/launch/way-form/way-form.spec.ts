import { ComponentFixture, TestBed } from '@angular/core/testing';
import { WayForm } from './way-form';

describe('WayForm', () => {
  let component: WayForm;
  let fixture: ComponentFixture<WayForm>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [WayForm],
    }).compileComponents();

    fixture = TestBed.createComponent(WayForm);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('server', { kind: 'ollama', label: 'Ollama', installed: true, running: true, base: 'http://127.0.0.1:11434/v1', loaded: {}, ways: [{ id: 'builtin', type: 'builtin', source: 'builtin' }], models: [{ id: 'qwen3', name: 'qwen3', pick_ctx: 32768 }], options: [], opts: {}, last_way: '', last_model: null });
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
