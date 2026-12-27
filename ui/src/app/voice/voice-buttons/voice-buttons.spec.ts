import { ComponentFixture, TestBed } from '@angular/core/testing';
import { VoiceButtons } from './voice-buttons';

describe('VoiceButtons', () => {
  let component: VoiceButtons;
  let fixture: ComponentFixture<VoiceButtons>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [VoiceButtons],
    }).compileComponents();

    fixture = TestBed.createComponent(VoiceButtons);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });
});
