import { ComponentFixture, TestBed } from '@angular/core/testing';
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
});
