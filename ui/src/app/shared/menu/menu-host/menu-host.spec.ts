import { ComponentFixture, TestBed } from '@angular/core/testing';
import { MenuHost } from './menu-host';

describe('MenuHost', () => {
  let component: MenuHost;
  let fixture: ComponentFixture<MenuHost>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [MenuHost],
    }).compileComponents();

    fixture = TestBed.createComponent(MenuHost);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
