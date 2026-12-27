import { ComponentFixture, TestBed } from '@angular/core/testing';
import { fakeServer } from '../../../server/fake-server';
import { Modals } from '../modals';
import { ModalHost } from './modal-host';

describe('ModalHost', () => {
  let fixture: ComponentFixture<ModalHost>;
  let modals: Modals;

  beforeEach(async () => {
    await TestBed.configureTestingModule({ imports: [ModalHost], providers: [fakeServer()] }).compileComponents();
    fixture = TestBed.createComponent(ModalHost);
    modals = TestBed.inject(Modals);
    await fixture.whenStable();
  });

  it('shows nothing without a question', () => {
    expect(fixture.nativeElement.querySelector('[role="dialog"]')).toBeNull();
  });

  it('shows the question and answers with the button clicked', async () => {
    const answer = modals.choose('Basalt is not running', 'Nothing answers.', [
      { id: 'again', label: 'Start Basalt again', primary: true },
      { id: 'conn', label: 'Use another model server' },
      { id: '', label: 'Not now' },
    ]);
    await fixture.whenStable();
    const card = fixture.nativeElement.querySelector('[role="dialog"]') as HTMLElement;
    expect(card.querySelector('h2')?.textContent).toBe('Basalt is not running');
    const buttons = [...card.querySelectorAll('.choices .btn')] as HTMLButtonElement[];
    expect(buttons.map((b) => b.textContent?.trim())).toEqual(['Start Basalt again', 'Use another model server', 'Not now']);
    buttons[1].click();
    expect(await answer).toBe('conn');
  });

  it('Esc leaves it with its cancel answer and goes no further (the settings under it stay open)', async () => {
    const answer = modals.confirm('Delete it?');
    await fixture.whenStable();
    let reachedTheDocument = false;
    const later = () => (reachedTheDocument = true);
    document.addEventListener('keydown', later);
    document.body.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
    document.removeEventListener('keydown', later);
    expect(await answer).toBe(false);
    expect(reachedTheDocument).toBe(false);
  });

  it('a prompt answers with what was typed when Enter is pressed', async () => {
    const answer = modals.prompt('Rename', 'old');
    await fixture.whenStable();
    const input = fixture.nativeElement.querySelector('input') as HTMLInputElement;
    expect(input.value).toBe('old');
    input.value = 'new';
    input.dispatchEvent(new Event('input'));
    input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter' }));
    expect(await answer).toBe('new');
  });
});
