import { ComponentFixture, TestBed } from '@angular/core/testing';
import { Voice } from '../../voice/voice';
import { VoiceSection } from './voice-section';

describe('VoiceSection', () => {
  let component: VoiceSection;
  let fixture: ComponentFixture<VoiceSection>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [VoiceSection],
    }).compileComponents();

    fixture = TestBed.createComponent(VoiceSection);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });

  it('offers only what this computer has and what there is to pick from', async () => {
    const voice = TestBed.inject(Voice);
    const model = { id: 'supertonic3', name: 'Supertonic 3', mb: 129, ready: true };
    const info = (windows: boolean) => ({
      ready: true, running: false, windows, languages: [], chosen: 'en', settings: { voice: 0 }, models: { recognizers: [], speech: [model] },
    });
    const section = component as unknown as { voices(): { value: string }[] };
    voice.setEnabled(true);
    voice.info.set(info(true));
    await fixture.whenStable();
    const page = fixture.nativeElement as HTMLElement;
    expect([!!page.querySelector('mx-hotkey-field'), section.voices().some(({ value }) => value === '-1')]).toEqual([true, true]);
    voice.info.set(info(false));
    await fixture.whenStable();
    expect([!!page.querySelector('mx-hotkey-field'), section.voices().some(({ value }) => value === '-1')]).toEqual([false, false]);
  });

  it('plays the voice that was picked, with Jarvis off', async () => {
    const voice = TestBed.inject(Voice);
    const sent: Record<string, unknown>[] = [];
    vi.spyOn(voice, 'post').mockImplementation((body) => {
      sent.push(body);
      return Promise.resolve({} as never);
    });
    const section = component as unknown as { setHeard(key: string, value: string): Promise<void> };
    await section.setHeard('voice', '3');
    expect(sent).toEqual([{ do: 'settings', values: { voice: 3 } }, { do: 'sample' }]);
    sent.length = 0;
    voice.attached.set(true);
    await section.setHeard('voice', '4');
    expect(sent).toEqual([{ do: 'settings', values: { voice: 4 } }]);
  });
});
