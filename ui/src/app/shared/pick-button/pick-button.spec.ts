import { ComponentFixture, TestBed } from '@angular/core/testing';
import { PickButton } from './pick-button';

describe('PickButton', () => {
  let component: PickButton;
  let fixture: ComponentFixture<PickButton>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [PickButton],
    }).compileComponents();

    fixture = TestBed.createComponent(PickButton);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('options', [{ value: 'a', label: 'A' }, { value: 'b', label: 'B' }]);
    fixture.componentRef.setInput('value', 'a');
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
