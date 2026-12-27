import { ComponentFixture, TestBed } from '@angular/core/testing';
import { EngineForm } from './engine-form';

describe('EngineForm', () => {
  let component: EngineForm;
  let fixture: ComponentFixture<EngineForm>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [EngineForm],
    }).compileComponents();

    fixture = TestBed.createComponent(EngineForm);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
