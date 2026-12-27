import { ComponentFixture, TestBed } from '@angular/core/testing';
import { SettingsGroup } from './settings-group';

describe('SettingsGroup', () => {
  let component: SettingsGroup;
  let fixture: ComponentFixture<SettingsGroup>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [SettingsGroup],
    }).compileComponents();

    fixture = TestBed.createComponent(SettingsGroup);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
