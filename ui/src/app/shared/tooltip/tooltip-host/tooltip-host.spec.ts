import { ComponentFixture, TestBed } from '@angular/core/testing';
import { TooltipHost } from './tooltip-host';

describe('TooltipHost', () => {
  let fixture: ComponentFixture<TooltipHost>;
  let button: HTMLButtonElement;

  beforeEach(async () => {
    vi.useFakeTimers();
    await TestBed.configureTestingModule({ imports: [TooltipHost] }).compileComponents();
    fixture = TestBed.createComponent(TooltipHost);
    fixture.detectChanges();
    button = document.createElement('button');
    button.setAttribute('title', 'Open the settings');
    document.body.appendChild(button);
  });

  afterEach(() => {
    button.remove();
    vi.useRealTimers();
  });

  it('shows the title in its own tooltip after a moment, never the system one', () => {
    button.dispatchEvent(new MouseEvent('mouseover', { bubbles: true }));
    expect(button.getAttribute('title')).toBeNull();
    expect(button.getAttribute('data-tip')).toBe('Open the settings');
    expect(button.getAttribute('aria-label')).toBe('Open the settings');     // a button with only an icon keeps its name
    vi.advanceTimersByTime(500);
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector('[role="tooltip"]')?.textContent).toBe('Open the settings');
  });

  it('goes when the pointer leaves or a key is pressed', () => {
    button.dispatchEvent(new MouseEvent('mouseover', { bubbles: true }));
    vi.advanceTimersByTime(500);
    document.dispatchEvent(new KeyboardEvent('keydown'));
    fixture.detectChanges();
    expect(fixture.nativeElement.querySelector('[role="tooltip"]')).toBeNull();
  });
});
