import { ComponentFixture, TestBed } from '@angular/core/testing';
import { AnswerState } from '../../answer/answer-state';
import { SideStatus } from './side-status';

describe('SideStatus', () => {
  let fixture: ComponentFixture<SideStatus>;
  let answer: AnswerState;
  const text = async () => {
    await fixture.whenStable();
    return (fixture.nativeElement as HTMLElement).textContent?.replace(/\s+/g, ' ').trim();
  };

  beforeEach(async () => {
    await TestBed.configureTestingModule({ imports: [SideStatus] }).compileComponents();
    fixture = TestBed.createComponent(SideStatus);
    answer = new AnswerState(true);
    fixture.componentRef.setInput('answer', answer);
  });

  it('says what it does now, and nothing once it is done', async () => {
    answer.waiting.set(true);
    expect(await text()).toBe('btwWaiting');
    answer.waiting.set(false);
    expect(await text()).toBe('thinking');
    answer.end();
    expect(await text()).toBe('');
    expect((fixture.nativeElement as HTMLElement).querySelector('.spin')).toBeNull();
  });
});
