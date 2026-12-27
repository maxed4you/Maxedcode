import { ComponentFixture, TestBed } from '@angular/core/testing';
import { UpdateVeil } from './update-veil';

describe('UpdateVeil', () => {
  let component: UpdateVeil;
  let fixture: ComponentFixture<UpdateVeil>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [UpdateVeil],
    }).compileComponents();

    fixture = TestBed.createComponent(UpdateVeil);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
