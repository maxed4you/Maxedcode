import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ToolStep } from '../tool-step';
import { NotRunCard } from './not-run-card';

describe('NotRunCard', () => {
  let component: NotRunCard;
  let fixture: ComponentFixture<NotRunCard>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [NotRunCard],
    }).compileComponents();

    fixture = TestBed.createComponent(NotRunCard);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('step', new ToolStep({ id: 'c1', name: 'read_file', args: { path: 'a.py' } }, null));
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
