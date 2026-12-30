import { ComponentFixture, TestBed } from '@angular/core/testing';
import { Layout } from '../../layout/layout';
import { SETTINGS_PARTS } from '../constants/settings-sections';
import { SettingsHome } from './settings-home';

describe('SettingsHome', () => {
  let fixture: ComponentFixture<SettingsHome>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [SettingsHome],
    }).compileComponents();

    fixture = TestBed.createComponent(SettingsHome);
    await fixture.whenStable();
  });

  it('shows every section and opens the one clicked', () => {
    const rows = [...fixture.nativeElement.querySelectorAll('button')] as HTMLButtonElement[];
    expect(rows.map((row) => row.dataset['section'])).toEqual(SETTINGS_PARTS.flatMap((part) => part.sections.map((section) => section.key)));
    rows.find((row) => row.dataset['section'] === 'voice')!.click();
    expect(TestBed.inject(Layout).settingsSection()).toBe('voice');
  });
});
