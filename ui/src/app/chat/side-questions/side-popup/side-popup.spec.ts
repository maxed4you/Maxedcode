import { ComponentFixture, TestBed } from '@angular/core/testing';
import { SidePopup } from './side-popup';

describe('SidePopup', () => {
  let component: SidePopup;
  let fixture: ComponentFixture<SidePopup>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [SidePopup],
    }).compileComponents();

    fixture = TestBed.createComponent(SidePopup);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
