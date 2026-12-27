import { ComponentFixture, TestBed } from '@angular/core/testing';
import { AnswersSection } from './answers-section';

describe('AnswersSection', () => {
  let component: AnswersSection;
  let fixture: ComponentFixture<AnswersSection>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [AnswersSection],
    }).compileComponents();

    fixture = TestBed.createComponent(AnswersSection);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
