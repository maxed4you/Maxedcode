import { ComponentFixture, TestBed } from '@angular/core/testing';
import { LaunchPanel } from './launch-panel';

describe('LaunchPanel', () => {
  let component: LaunchPanel;
  let fixture: ComponentFixture<LaunchPanel>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [LaunchPanel],
    }).compileComponents();

    fixture = TestBed.createComponent(LaunchPanel);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
