import { ComponentFixture, TestBed } from '@angular/core/testing';
import { AskCard } from './ask-card';

describe('AskCard', () => {
  let component: AskCard;
  let fixture: ComponentFixture<AskCard>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [AskCard],
    }).compileComponents();

    fixture = TestBed.createComponent(AskCard);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('options', ['yes', 'no']);
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
