import { ComponentFixture, TestBed } from '@angular/core/testing';
import { EffortTrack } from './effort-track';

describe('EffortTrack', () => {
  let component: EffortTrack;
  let fixture: ComponentFixture<EffortTrack>;
  const slider = () => fixture.nativeElement.querySelector('input') as HTMLInputElement;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [EffortTrack],
    }).compileComponents();

    fixture = TestBed.createComponent(EffortTrack);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('levels', ['low', 'medium', 'high']);
    fixture.componentRef.setInput('level', 'medium');
    await fixture.whenStable();
  });

  it('stands at the level it was given and tells the one it is moved to', () => {
    expect(slider().value).toBe('1');
    const told: string[] = [];
    component.level.subscribe((level) => told.push(level));
    slider().value = '2';
    slider().dispatchEvent(new Event('input'));
    expect(told).toEqual(['high']);
  });

  it('cannot be moved when the model has one level', async () => {
    fixture.componentRef.setInput('levels', ['on']);
    await fixture.whenStable();
    expect(slider().disabled).toBe(true);
  });
});
