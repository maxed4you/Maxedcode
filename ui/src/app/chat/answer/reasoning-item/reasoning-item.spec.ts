import { ComponentFixture, TestBed } from '@angular/core/testing';
import { ReasoningItem } from './reasoning-item';

describe('ReasoningItem', () => {
  let component: ReasoningItem;
  let fixture: ComponentFixture<ReasoningItem>;

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [ReasoningItem],
    }).compileComponents();

    fixture = TestBed.createComponent(ReasoningItem);
    component = fixture.componentInstance;
    await fixture.whenStable();
  });

  it('should create', () => {
    expect(component).toBeTruthy();
  });

  it('brief details fold it to one line, and a click opens it', async () => {
    fixture.componentRef.setInput('text', 'because');
    fixture.componentRef.setInput('terse', true);
    await fixture.whenStable();
    const page = fixture.nativeElement as HTMLElement;
    expect(page.querySelector('.think')).toBeNull();
    page.querySelector<HTMLElement>('.step-head')!.click();
    await fixture.whenStable();
    expect(page.querySelector('.think')?.textContent).toBe('because');
  });
});
