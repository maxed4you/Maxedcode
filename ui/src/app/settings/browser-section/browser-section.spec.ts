import { ComponentFixture, TestBed } from '@angular/core/testing';
import { BrowserSection } from './browser-section';

describe('BrowserSection', () => {
  let component: BrowserSection;
  let fixture: ComponentFixture<BrowserSection>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [BrowserSection],
    }).compileComponents();

    fixture = TestBed.createComponent(BrowserSection);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
