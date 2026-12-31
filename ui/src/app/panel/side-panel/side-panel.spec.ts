import { ComponentFixture, TestBed } from '@angular/core/testing';
import { Menus } from '../../shared/menu/menus';
import { isItem } from '../../shared/menu/menu-rows';
import { Panel } from '../panel';
import { SidePanel } from './side-panel';

describe('SidePanel', () => {
  let component: SidePanel;
  let fixture: ComponentFixture<SidePanel>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [SidePanel],
    }).compileComponents();

    fixture = TestBed.createComponent(SidePanel);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });

  it('closes the other tabs from the menu of a tab, and lists them all at the end of the strip', async () => {
    const panel = TestBed.inject(Panel);
    const menus = TestBed.inject(Menus);
    const rows = () => (menus.current()?.entries ?? []).filter(isItem);
    const page = fixture.nativeElement as HTMLElement;
    panel.close(...panel.tabs().map((tab) => tab.id));
    panel.openFile('a.txt');
    await fixture.whenStable();
    expect(page.querySelector('.all')).toBeNull();
    panel.openFile('b.txt');
    await fixture.whenStable();

    page.querySelector<HTMLElement>('.all')!.click();
    expect(rows().map((row) => row.label).slice(0, 2)).toEqual(['a.txt', 'b.txt']);
    expect(rows()[1].checked).toBe(true);
    rows()[0].run!();
    expect(panel.active()).toBe(panel.tabs()[0].id);

    page.querySelector('.tab')!.dispatchEvent(new MouseEvent('contextmenu', { cancelable: true }));
    rows()[1].run!();
    expect(panel.tabs().map((tab) => tab.label)).toEqual(['a.txt']);
  });
});
