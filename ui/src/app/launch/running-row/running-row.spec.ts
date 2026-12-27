import { ComponentFixture, TestBed } from '@angular/core/testing';
import { RunningRow } from './running-row';

describe('RunningRow', () => {
  let component: RunningRow;
  let fixture: ComponentFixture<RunningRow>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [RunningRow],
    }).compileComponents();

    fixture = TestBed.createComponent(RunningRow);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('running', { label: 'KoboldCpp', model: 'qwen3', base: 'http://127.0.0.1:5001/v1' });
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
