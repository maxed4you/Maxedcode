import { ComponentFixture, TestBed } from '@angular/core/testing';
import { LaunchJob } from './launch-job';

describe('LaunchJob', () => {
  let component: LaunchJob;
  let fixture: ComponentFixture<LaunchJob>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [LaunchJob],
    }).compileComponents();

    fixture = TestBed.createComponent(LaunchJob);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
