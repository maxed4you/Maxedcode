import { ComponentFixture, TestBed } from '@angular/core/testing';
import { SettingsTabs } from './settings-tabs';

describe('SettingsTabs', () => {
  let component: SettingsTabs;
  let fixture: ComponentFixture<SettingsTabs>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [SettingsTabs],
    }).compileComponents();

    fixture = TestBed.createComponent(SettingsTabs);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('tabs', [
      { key: 'skills', label: 'Skills', count: 7 },
      { key: 'tools', label: 'Tools' },
    ]);
    fixture.componentRef.setInput('shown', 'skills');
    await fixture.whenStable();
  });

  it('shows each tab with its count and changes to the one clicked', async () => {
    const tabs = [...fixture.nativeElement.querySelectorAll('button')] as HTMLButtonElement[];
    expect(tabs.map((tab) => tab.textContent?.replace(/\s+/g, ' ').trim())).toEqual(['Skills 7', 'Tools']);
    tabs[1].click();
    await fixture.whenStable();
    expect(component.shown()).toBe('tools');
    expect(tabs[1].getAttribute('aria-selected')).toBe('true');
  });
});
