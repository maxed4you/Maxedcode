import { ComponentFixture, TestBed } from '@angular/core/testing';
import { NumberField } from './number-field';

describe('NumberField', () => {
  let fixture: ComponentFixture<NumberField>;
  let told: string[];
  const buttons = () => [...fixture.nativeElement.querySelectorAll('.box button')] as HTMLButtonElement[];
  const field = () => fixture.nativeElement.querySelector('input') as HTMLInputElement;
  const type = (text: string) => {
    field().value = text;
    field().dispatchEvent(new Event('change'));
  };

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [NumberField],
    }).compileComponents();

    fixture = TestBed.createComponent(NumberField);
    fixture.componentRef.setInput('value', '');
    fixture.componentRef.setInput('usual', '1');
    fixture.componentRef.setInput('step', 0.1);
    fixture.componentRef.setInput('max', 2);
    told = [];
    fixture.componentInstance.changed.subscribe((value) => told.push(value));
    await fixture.whenStable();
  });

  it('steps from the usual value when none is set', () => {
    buttons()[0].click();
    buttons()[1].click();
    expect(told).toEqual(['0.9', '1.1']);
  });

  it('takes a typed number too, kept inside the limits; what is no number is not taken', () => {
    type('0,7');
    type('9');
    type('warm');
    type('');
    expect(told).toEqual(['0.7', '2', '']);
  });

  it('goes back to the usual value with its button', async () => {
    fixture.componentRef.setInput('value', '0.3');
    await fixture.whenStable();
    (fixture.nativeElement.querySelector('button') as HTMLButtonElement).click();
    expect(told).toEqual(['']);
  });
});
