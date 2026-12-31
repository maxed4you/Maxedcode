import { ComponentFixture, TestBed } from '@angular/core/testing';
import { HotkeyField } from './hotkey-field';

describe('HotkeyField', () => {
  let component: HotkeyField;
  let fixture: ComponentFixture<HotkeyField>;
  const field = () => fixture.nativeElement.querySelector('.keys') as HTMLButtonElement;
  const press = (init: KeyboardEventInit) => field().dispatchEvent(new KeyboardEvent('keydown', { bubbles: true, cancelable: true, ...init }));

  beforeEach(async () => {
    await TestBed.configureTestingModule({
      imports: [HotkeyField],
    }).compileComponents();

    fixture = TestBed.createComponent(HotkeyField);
    component = fixture.componentInstance;
    fixture.componentRef.setInput('value', 'ctrl+alt+space');
    await fixture.whenStable();
  });

  it('takes the combination pressed after a click, and no key before it', async () => {
    press({ code: 'KeyJ', ctrlKey: true });
    expect(component.value()).toBe('ctrl+alt+space');
    field().click();
    press({ code: 'ControlLeft', key: 'Control', ctrlKey: true });
    await fixture.whenStable();
    expect(field().textContent).toContain('Ctrl + …');
    press({ code: 'KeyJ', key: 'j', ctrlKey: true, altKey: true });
    await fixture.whenStable();
    expect(component.value()).toBe('ctrl+alt+j');
    expect(field().textContent?.trim()).toBe('Ctrl + Alt + J');
  });

  it('Esc leaves it as it was and goes no further (the settings stay open)', () => {
    const outside = vi.fn();
    document.addEventListener('keydown', outside);
    document.body.append(fixture.nativeElement);
    field().click();
    press({ code: 'Escape', key: 'Escape' });
    document.removeEventListener('keydown', outside);
    expect(component.value()).toBe('ctrl+alt+space');
    expect(outside).not.toHaveBeenCalled();
  });

  it('the cross takes it away', () => {
    (fixture.nativeElement.querySelector('.clear') as HTMLButtonElement).click();
    expect(component.value()).toBe('');
  });
});
