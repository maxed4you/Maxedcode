import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ChoiceBar } from './choice-bar';

describe('ChoiceBar', () => {
  let component: ChoiceBar;
  let fixture: ComponentFixture<ChoiceBar>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [ChoiceBar],
    }).compileComponents();

    fixture = TestBed.createComponent(ChoiceBar);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('options', [
      { value: 'full', label: 'Detailed' },
      { value: 'terse', label: 'Short' },
    ]);
    fixture.componentRef.setInput('value', 'full');
    await fixture.whenStable();
  });

  it('shows which choice is on and picks another with a click', async () => {
    const buttons = () => [...fixture.nativeElement.querySelectorAll('button')] as HTMLButtonElement[];
    expect(buttons().map((button) => button.getAttribute('aria-checked'))).toEqual(['true', 'false']);
    buttons()[1].click();
    await fixture.whenStable();
    expect(component.value()).toBe('terse');
    expect(buttons().map((button) => button.getAttribute('aria-checked'))).toEqual(['false', 'true']);
  });
});
