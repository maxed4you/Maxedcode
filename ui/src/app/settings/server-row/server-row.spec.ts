import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ServerRow } from './server-row';

describe('ServerRow', () => {
  let component: ServerRow;
  let fixture: ComponentFixture<ServerRow>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [ServerRow],
    }).compileComponents();

    fixture = TestBed.createComponent(ServerRow);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('server', { label: 'Ollama', kind: 'ollama', base: 'http://127.0.0.1:11434/v1', running: true, models: ['qwen3'] });
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
