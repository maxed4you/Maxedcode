import { ComponentFixture, TestBed } from '@angular/core/testing';
import { LaunchSection } from './launch-section';

describe('LaunchSection', () => {
  let component: LaunchSection;
  let fixture: ComponentFixture<LaunchSection>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [LaunchSection],
    }).compileComponents();

    fixture = TestBed.createComponent(LaunchSection);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
