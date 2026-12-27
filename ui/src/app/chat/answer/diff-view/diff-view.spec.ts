import { ComponentFixture, TestBed } from '@angular/core/testing';
import { DiffView } from './diff-view';

describe('DiffView', () => {
  let component: DiffView;
  let fixture: ComponentFixture<DiffView>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [DiffView],
    }).compileComponents();

    fixture = TestBed.createComponent(DiffView);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('lines', [['+', 'added line'], ['-', 'removed line']]);
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
