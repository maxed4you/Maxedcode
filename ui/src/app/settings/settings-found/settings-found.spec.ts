import { ComponentFixture, TestBed } from '@angular/core/testing';
import { Language } from '../../language/language';
import { Layout } from '../../layout/layout';
import { fakeServer } from '../../server/fake-server';
import { SettingsFound } from './settings-found';

const TEXTS = {
  voiceTab: 'Voice',
  'voice.tabHear': 'How it hears',
  'voice.mic': 'Microphone',
  'voice.wake': 'Answer to its name',
  'voice.wakeSub': 'The microphone listens all the time',
  theme: 'Appearance',
};

describe('SettingsFound', () => {
  let fixture: ComponentFixture<SettingsFound>;
  const names = () => [...fixture.nativeElement.querySelectorAll('.name')].map((name) => (name as HTMLElement).textContent);

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [SettingsFound],
      providers: [fakeServer({ '/api/texts': { lang: 'en', texts: TEXTS, languages: [] } })],
    }).compileComponents();
    await TestBed.inject(Language).use('en');
    fixture = TestBed.createComponent(SettingsFound);
    fixture.componentRef.setInput('words', 'microphone');
    await fixture.whenStable();
  });

  it('finds a row by its name first, then by the line about it', () => {
    expect(names()).toEqual(['Microphone', 'Answer to its name']);
  });

  it('opens the row where it is: its section, its tab, the row itself', () => {
    fixture.nativeElement.querySelector('button').click();
    const layout = TestBed.inject(Layout);
    expect([layout.settingsSection(), layout.settingsTab(), layout.settingsRow()]).toEqual(['voice', 'hear', 'Microphone']);
  });

  it('says so when nothing fits', async () => {
    fixture.componentRef.setInput('words', 'no such thing');
    await fixture.whenStable();
    expect(names()).toEqual([]);
    expect(fixture.nativeElement.querySelector('p')).toBeTruthy();
  });
});
