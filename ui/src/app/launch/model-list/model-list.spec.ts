import { ComponentFixture, TestBed } from '@angular/core/testing';
import { fakeServer } from '../../server/fake-server';
import { ModelList } from './model-list';

describe('ModelList', () => {
  let component: ModelList;
  let fixture: ComponentFixture<ModelList>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [ModelList],
      providers: [fakeServer({ 'POST /api/launch': { servers: [] } })],
    }).compileComponents();

    fixture = TestBed.createComponent(ModelList);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('server', { kind: 'ollama', label: 'Ollama', installed: true, running: true, base: 'http://127.0.0.1:11434/v1', loaded: {}, ways: [{ id: 'builtin', type: 'builtin', source: 'builtin' }], models: [{ id: 'qwen3', name: 'qwen3', pick_ctx: 32768 }], options: [], opts: {}, last_way: '', last_model: null });
    fixture.componentRef.setInput('chosen', { way: 'builtin', wayObject: { id: 'builtin', type: 'builtin', source: 'builtin' }, model: { id: 'qwen3', name: 'qwen3' }, ctx: 32768, opts: {} });
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });

  it('shows a row for each model, the chosen one picked', () => {
    const rows = [...fixture.nativeElement.querySelectorAll('[role=radio]')] as HTMLElement[];
    expect(rows.map((row) => row.querySelector('.name')?.textContent)).toEqual(['qwen3']);
    expect(rows[0].getAttribute('aria-checked')).toBe('true');
  });
});
