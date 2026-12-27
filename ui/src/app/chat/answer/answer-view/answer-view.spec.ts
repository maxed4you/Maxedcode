import { ComponentFixture, TestBed } from '@angular/core/testing';
import { AnswerState } from '../answer-state';
import { AnswerView } from './answer-view';

describe('AnswerView', () => {
  let component: AnswerView;
  let fixture: ComponentFixture<AnswerView>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [AnswerView],
    }).compileComponents();

    fixture = TestBed.createComponent(AnswerView);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('answer', new AnswerState(true));
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
