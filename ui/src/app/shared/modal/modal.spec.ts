import { TestBed } from '@angular/core/testing';
import { fakeServer } from '../../server/fake-server';
import { ModalService } from './modal';

/** The dialog in the page, as a person meets it: its buttons, Esc, the field. */
describe('ModalService', () => {
  let modal: ModalService;

  const card = () => document.querySelector('mx-service-modal [role="dialog"]') as HTMLElement | null;
  const buttons = () => [...(card()?.querySelectorAll('.actions .btn') ?? [])] as HTMLButtonElement[];
  const shown = () => new Promise((done) => setTimeout(done));

  beforeEach(() => {
    TestBed.configureTestingModule({ providers: [fakeServer()] });
    modal = TestBed.inject(ModalService);
  });

  afterEach(() => document.querySelectorAll('.cdk-overlay-container').forEach((el) => (el.innerHTML = '')));

  it('a confirmation shows its text and answers true for its button', async () => {
    const answer = modal.confirm({ title: 'Delete it?', content: 'It goes for good.', confirmLabel: 'Delete', danger: true });
    await shown();
    expect(card()?.querySelector('h2')?.textContent).toBe('Delete it?');
    expect(buttons().map((b) => b.textContent?.trim())).toEqual(['cancel', 'Delete']);
    buttons()[1].click();
    expect(await answer).toBe(true);
  });

  it('Esc leaves it with false and goes no further (the settings under it stay open)', async () => {
    const answer = modal.confirm({ content: 'Delete it?' });
    await shown();
    let reachedTheDocument = false;
    const later = () => (reachedTheDocument = true);
    document.addEventListener('keydown', later);
    card()!.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }));
    document.removeEventListener('keydown', later);
    expect(await answer).toBe(false);
    expect(reachedTheDocument).toBe(false);
  });

  it('a prompt gives what was typed, Enter pressing its main button', async () => {
    const answer = modal.prompt({ title: 'Rename', value: 'old' });
    await shown();
    const input = card()!.querySelector('input') as HTMLInputElement;
    expect(input.value).toBe('old');
    input.value = 'new name';
    input.dispatchEvent(new Event('input'));
    input.dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter' }));
    expect(await answer).toBe('new name');
  });

  it('more than two buttons: one under the other, the result is the action of the one clicked', async () => {
    const answer = modal.openModal<string>({
      title: 'Basalt is not running',
      buttons: [
        { name: 'Start Basalt again', kind: 'main', action: () => 'again' },
        { name: 'Use another model server', action: () => 'conn' },
        { name: 'Not now', action: () => 'later' },
      ],
    });
    await shown();
    expect(card()?.querySelector('.actions.list')).not.toBeNull();
    buttons()[1].click();
    expect(await answer).toBe('conn');
  });
});
