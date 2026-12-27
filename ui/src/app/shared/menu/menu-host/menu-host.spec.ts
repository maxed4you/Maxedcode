import { ComponentFixture, TestBed } from '@angular/core/testing';
import { Menus } from '../menus';
import { MenuHost } from './menu-host';

describe('MenuHost', () => {
  let fixture: ComponentFixture<MenuHost>;
  let menus: Menus;

  beforeEach(async () => {
    await TestBed.configureTestingModule({ imports: [MenuHost] }).compileComponents();
    fixture = TestBed.createComponent(MenuHost);
    menus = TestBed.inject(Menus);
    await fixture.whenStable();
  });

  function openOne(): void {
    menus.show(document.body, [{ label: 'One', run: () => undefined }]);
  }

  it('closes the menu when the window loses the focus or changes its size', () => {
    openOne();
    window.dispatchEvent(new Event('blur'));
    expect(menus.current()).toBeNull();
    openOne();
    window.dispatchEvent(new Event('resize'));
    expect(menus.current()).toBeNull();
  });

  it('closes only the menu on Escape, and says so (a dialog under it stays)', () => {
    openOne();
    const escape = new KeyboardEvent('keydown', { key: 'Escape', cancelable: true });
    document.dispatchEvent(escape);
    expect(menus.current()).toBeNull();
    expect(escape.defaultPrevented).toBe(true);
  });
});
