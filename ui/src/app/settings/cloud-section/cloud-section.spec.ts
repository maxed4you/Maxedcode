import { ComponentFixture, TestBed } from '@angular/core/testing';
import { CloudSection } from './cloud-section';

describe('CloudSection', () => {
  let component: CloudSection;
  let fixture: ComponentFixture<CloudSection>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [CloudSection],
    }).compileComponents();

    fixture = TestBed.createComponent(CloudSection);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
