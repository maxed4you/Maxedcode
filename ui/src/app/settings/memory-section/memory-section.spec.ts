import { ComponentFixture, TestBed } from '@angular/core/testing';
import { MemorySection } from './memory-section';

describe('MemorySection', () => {
  let component: MemorySection;
  let fixture: ComponentFixture<MemorySection>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [MemorySection],
    }).compileComponents();

    fixture = TestBed.createComponent(MemorySection);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
