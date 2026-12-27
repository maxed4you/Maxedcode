import { ComponentFixture, TestBed } from '@angular/core/testing';
import { SettingRow } from './setting-row';

describe('SettingRow', () => {
  let component: SettingRow;
  let fixture: ComponentFixture<SettingRow>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [SettingRow],
    }).compileComponents();

    fixture = TestBed.createComponent(SettingRow);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('label', 'Label');
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
