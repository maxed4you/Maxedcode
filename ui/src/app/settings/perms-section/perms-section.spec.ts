import { ComponentFixture, TestBed } from '@angular/core/testing';
import { PermsSection } from './perms-section';

describe('PermsSection', () => {
  let component: PermsSection;
  let fixture: ComponentFixture<PermsSection>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [PermsSection],
    }).compileComponents();

    fixture = TestBed.createComponent(PermsSection);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
