import { TestBed } from '@angular/core/testing';
import { Layout } from '../layout/layout';
import { SettingRow } from './setting-row/setting-row';

describe('FoundHere', () => {
  it('marks the row the search leads to, and only that one', async () => {
    await TestBed.configureTestingModule({ imports: [SettingRow] }).compileComponents();
    const row = (label: string) => {
      const fixture = TestBed.createComponent(SettingRow);
      fixture.componentRef.setInput('label', label);
      return fixture;
    };
    const [microphone, speakers] = [row('Microphone'), row('Speakers')];
    TestBed.inject(Layout).openSettings('voice', 'hear', 'Microphone');
    await microphone.whenStable();
    await speakers.whenStable();
    expect(microphone.nativeElement.classList.contains('found')).toBe(true);
    expect(speakers.nativeElement.classList.contains('found')).toBe(false);
  });
});
