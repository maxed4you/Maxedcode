import { ComponentFixture, TestBed } from '@angular/core/testing';
import { AnswerState } from '../../answer/answer-state';
import { SideQuestion } from './side-question';

describe('SideQuestion', () => {
  let component: SideQuestion;
  let fixture: ComponentFixture<SideQuestion>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [SideQuestion],
    }).compileComponents();

    fixture = TestBed.createComponent(SideQuestion);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('question', 'Why?');
    fixture.componentRef.setInput('answer', new AnswerState(true));
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
