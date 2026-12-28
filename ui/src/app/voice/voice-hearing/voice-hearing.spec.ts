import { ComponentFixture, TestBed } from '@angular/core/testing';
import { Voice } from '../voice';
import { VoiceHearing } from './voice-hearing';

describe('VoiceHearing', () => {
  let fixture: ComponentFixture<VoiceHearing>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({ imports: [VoiceHearing] }).compileComponents();
    fixture = TestBed.createComponent(VoiceHearing);
    await fixture.whenStable();
  });

  it('shows the words heard so far, and nothing without them', async () => {
    expect(fixture.nativeElement.querySelector('.hearing')).toBeNull();
    TestBed.inject(Voice).hearing.set('открой файл');
    await fixture.whenStable();
    expect(fixture.nativeElement.querySelector('.words').textContent).toBe('открой файл');
  });
});
