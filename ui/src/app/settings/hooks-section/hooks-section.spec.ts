import { ComponentFixture, TestBed } from '@angular/core/testing';
import { HooksSection } from './hooks-section';

describe('HooksSection', () => {
  let component: HooksSection;
  let fixture: ComponentFixture<HooksSection>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [HooksSection],
    }).compileComponents();

    fixture = TestBed.createComponent(HooksSection);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
