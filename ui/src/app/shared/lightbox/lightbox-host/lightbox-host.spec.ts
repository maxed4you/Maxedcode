import { ComponentFixture, TestBed } from '@angular/core/testing';
import { LightboxHost } from './lightbox-host';

describe('LightboxHost', () => {
  let component: LightboxHost;
  let fixture: ComponentFixture<LightboxHost>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [LightboxHost],
    }).compileComponents();

    fixture = TestBed.createComponent(LightboxHost);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
